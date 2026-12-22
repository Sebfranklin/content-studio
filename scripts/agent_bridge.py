#!/usr/bin/env python3
"""agent_bridge.py - poll the agent queue and hand a sentence to the coding agent.

Usage:
  agent_bridge.py [--dry-run] [--thread-id ID]
Runs from a systemd timer every 20s. Claims one queued record with a 90s lease
(state/queue-agent.jsonl), submits it to the running T3 thread through
acp-mcp-call t3_thread_send, and marks it done. A dead owner's lease expires and
the record is re-claimed (max 3 attempts). If the agent cannot be reached the
record goes back to queued and state/agent_session.json heartbeat goes stale, so
/status reports "agent: down" honestly.

Exit codes: 0 ok/nothing to do, 1 submission failed.
"""
import json, os, subprocess, sys, time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if HERE not in sys.path:
    sys.path.insert(0, HERE)
from state_lib import env, read_json, write_json  # noqa: E402
import queue as qlib  # noqa: E402

STATE = os.path.join(ROOT, "state")
SESSION = os.path.join(STATE, "agent_session.json")
THREAD_FILE = os.path.join(STATE, "agent_thread.json")
OWNER = "bridge-" + str(os.getpid())


BRIDGE_ENV = os.path.expanduser("~/.dsh/t3-bridge.env")
AUTH_COOLDOWN_FILE = os.path.join(STATE, "auth_alert.json")


def _live_token():
    """Find a current T3_ACP_MCP_AUTHORIZATION in our own env or a parent process.

    The token rotates; the bridge env file goes stale silently. Reading the
    live process chain means a rotated token self-heals without a manual edit.
    """
    # systemd timer's parent is PID 1: no live T3 env exists in this chain.
    # The only fresh source is a token a *newer* bridge/interactive process wrote
    # to the env file after ours was loaded. Prefer the newest token on disk
    # over our (possibly stale) inherited copy, but never invent one.
    try:
        disk = {}
        for line in open(BRIDGE_ENV, encoding="utf-8"):
            if "=" in line:
                k, _, v = line.strip().partition("=")
                disk[k.strip()] = v.strip().strip('"')
        dtok = disk.get("T3_ACP_MCP_AUTHORIZATION", "")
        own = os.environ.get("T3_ACP_MCP_AUTHORIZATION", "")
        if dtok and dtok != own:
            return dtok
    except Exception:
        pass
    pid = os.getppid()
    for _ in range(12):
        try:
            with open("/proc/%d/environ" % pid, "rb") as f:
                for part in f.read().split(b"\0"):
                    if part.startswith(b"T3_ACP_MCP_AUTHORIZATION="):
                        tok = part.split(b"=", 1)[1].decode(errors="replace").strip()
                        if tok:
                            return tok
        except Exception:
            pass
        try:
            with open("/proc/%d/stat" % pid) as f:
                pid = int(f.read().rsplit(")", 1)[1].split()[1])
        except Exception:
            break
        if pid <= 1:
            break
    return os.environ.get("T3_ACP_MCP_AUTHORIZATION", "")


def _refresh_bridge_env():
    tok = _live_token()
    if not tok:
        return False
    cur = ""
    try:
        cur = env("T3_ACP_MCP_AUTHORIZATION") or ""
    except Exception:
        cur = os.environ.get("T3_ACP_MCP_AUTHORIZATION", "")
    if tok == cur and tok == os.environ.get("T3_ACP_MCP_AUTHORIZATION", ""):
        return True
    vals = {
        "T3_ACP_MCP_NODE": os.environ.get("T3_ACP_MCP_NODE", ""),
        "T3_ACP_MCP_ENDPOINT": os.environ.get("T3_ACP_MCP_ENDPOINT", ""),
        "T3_ACP_MCP_AUTHORIZATION": tok,
        "CONTENT_AGENT_THREAD_ID": current_thread() or "",
    }
    try:
        os.makedirs(os.path.dirname(BRIDGE_ENV), exist_ok=True)
        tmp = BRIDGE_ENV + ".tmp.%d" % os.getpid()
        with open(tmp, "w") as f:
            for k, v in vals.items():
                f.write('%s="%s"\n' % (k, v.replace("\\", "\\\\").replace('"', '\\"')))
        os.chmod(tmp, 0o600)
        os.replace(tmp, BRIDGE_ENV)
        os.environ["T3_ACP_MCP_AUTHORIZATION"] = tok
        return True
    except Exception:
        return False


def _is_auth_error(res):
    txt = json.dumps(res or {}) + str((res or {}).get("error", ""))
    return ("401" in txt or "Unauthorized" in txt or "unauthorized" in txt)


def _is_parent_inactive(res):
    txt = json.dumps(res or {}) + str((res or {}).get("error", ""))
    return "parent_not_active" in txt or "no longer owns an active thread run" in txt


def _error_summary(res, limit=300):
    """Compact error text with the real cause (auth/parent tokens) near the start,
    a middle chunk carrying the error message, and the raw payload tail."""
    import re as _re
    try:
        raw = json.dumps(res or {}, ensure_ascii=False)
    except Exception:
        raw = str(res)
    extra = str((res or {}).get("error", "")) if isinstance(res, dict) else ""
    full = raw + " " + extra
    tokens = []
    for tok in ("HTTP 401", "Unauthorized", "unauthorized", "parent_not_active", "HTTP 403", "HTTP 429"):
        if tok in full and tok not in tokens:
            tokens.append(tok)
    if _re.search(r"\b401\b", full) and not any("401" in t for t in tokens):
        tokens.append("401")
    head = ("[" + ",".join(tokens) + "] ") if tokens else ""
    tail = raw[-20:]
    # Middle chunk: prefer the explicit error string; fall back to a middle slice of raw.
    mid = extra.strip()
    if not mid and len(raw) > 40:
        mid = raw[len(raw)//3:len(raw)//3 + 120]
    mid = mid[:120]
    # Keep the full message ending with the last 20 chars of the raw payload.
    room = max(40, limit - len(head) - len(tail) - 6)
    mid = mid[:room]
    msg = head + mid + " ... " + tail
    if len(msg) > limit:
        msg = msg[:limit]
    if not msg.endswith(tail):
        msg = msg[:max(0, limit - len(tail))] + tail
    return msg


def _alert_auth_once(detail="", kind="auth"):
    """Tell Franklin in the content chat once per 6h. kind: auth | parent."""
    try:
        prev = read_json(AUTH_COOLDOWN_FILE, {}) or {}
        key = "at_parent" if kind == "parent" else "at_auth"
        if time.time() - float(prev.get(key, 0)) < 6 * 3600:
            return
    except Exception:
        prev = {}
    try:
        import botclient
        if kind == "parent":
            msg = ("⚠ Telegram messages are NOT reaching the agent right now: T3 says the "
                   "target thread has no active run (parent_not_active). They stay queued "
                   "and will deliver once that thread is active again. Latest: " + str(detail)[:300])
        else:
            msg = ("⚠ Bridge auth rejected (T3 token rotated?). Telegram messages will queue "
                   "until /data/home/.dsh/t3-bridge.env is refreshed. Latest: " + str(detail)[:300])
        botclient.BotClient().send(msg)
        botclient.outbox_flush()
        try:
            prev = read_json(AUTH_COOLDOWN_FILE, {}) or {}
            prev["at_parent" if kind == "parent" else "at_auth"] = time.time()
            prev["detail"] = str(detail)[:300]
            write_json(AUTH_COOLDOWN_FILE, prev)
        except Exception:
            pass
    except Exception:
        pass


def t3_call(tool, args, timeout=60):
    node = os.environ.get("T3_ACP_MCP_NODE", "")
    if not node:
        return {"ok": False, "error": "T3_ACP_MCP_NODE not set"}
    cmd = [node, "acp-mcp-call", tool, json.dumps(args)]
    envd = dict(os.environ)
    envd["ELECTRON_RUN_AS_NODE"] = "1"
    try:
        p = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, env=envd)
    except subprocess.TimeoutExpired:
        return {"ok": False, "error": "t3 bridge call timed out after %ss" % timeout}
    out = (p.stdout or "").strip()
    if not out:
        return {"ok": False, "error": (p.stderr or "")[-300:]}
    try:
        return json.loads(out)
    except Exception:
        return {"ok": False, "error": "non-JSON bridge response (rc=%s): %s" % (p.returncode, out[-300:])}


def current_thread():
    tf = read_json(THREAD_FILE, {}) or {}
    if tf.get("threadId"):
        return tf["threadId"]
    return os.environ.get("CONTENT_AGENT_THREAD_ID", "")


def submit(text, thread_id, dry_run=False):
    if dry_run:
        return {"ok": True, "dry_run": True, "threadId": thread_id}
    msg = ("[content-workflow] A Telegram message is waiting for you. "
           "Do the work, then reply to the content chat with: "
           "python3 scripts/content_bot.py say \"<your reply>\".\n\n" + text)
    return t3_call("t3_thread_send", {"threadId": thread_id, "message": msg})


def beat(alive, detail=""):
    write_json(SESSION, {"heartbeat": time.time() if alive else 0,
                         "state": "alive" if alive else "down",
                         "detail": str(detail)[:200],
                         "updated_at": time.time()})


def main():
    dry = "--dry-run" in sys.argv
    thread = ""
    for i, a in enumerate(sys.argv):
        if a == "--thread-id" and i + 1 < len(sys.argv):
            thread = sys.argv[i + 1]
    thread = thread or current_thread()
    if not thread:
        beat(False, "no thread id (set state/agent_thread.json)")
        print(json.dumps({"ok": False, "error": "no thread id"}))
        return 1
    _refresh_bridge_env()
    rec = qlib.claim("agent", OWNER, lease=90, max_attempts=3)
    if rec is None:
        _prev = read_json(SESSION, {}) or {}
        if _prev.get("state") != "down" or (time.time() - float(_prev.get("updated_at", 0)) > 600):
            beat(True, "idle")
        print(json.dumps({"ok": True, "claimed": None}))
        return 0
    # Record that we are about to submit so a crash after the send does not cause
    # the same sentence to be sent a second time on the next tick.
    qlib.mark(rec.get("id"), "submitting", thread, owner=OWNER)
    try:
        res = submit(rec.get("text", ""), thread, dry_run=dry)
    except Exception as _e:
        res = {"ok": False, "error": str(_e)[:200]}
    # Success requires an explicit ok/structuredContent AND no error payload.
    ok = (bool(res.get("ok")) or bool(res.get("structuredContent"))) and not res.get("error")
    if not ok and _is_auth_error(res):
        # Token rotated since the env file was written: refresh and retry ONCE
        # in this tick instead of burning the record's attempts silently.
        if _refresh_bridge_env():
            try:
                res = submit(rec.get("text", ""), thread, dry_run=dry)
            except Exception as _e:
                res = {"ok": False, "error": str(_e)[:200]}
            ok = (bool(res.get("ok")) or bool(res.get("structuredContent"))) and not res.get("error")
        if not ok:
            _alert_auth_once(_error_summary(res), kind="parent" if _is_parent_inactive(res) else "auth")
    if ok:
        qlib.finish("agent", rec["id"], OWNER, result="submitted")
        beat(True, "submitted " + rec["id"])
        print(json.dumps({"ok": True, "claimed": rec["id"], "submitted": True}))
        return 0
    # Failure: release the lease so the next tick can retry (attempts already bumped);
    # only a record that has spent its attempts becomes terminal failed.
    if _is_parent_inactive(res):
        _pc = int(rec.get("park_count", 0)) + 1
        if _pc >= 12 or (time.time() - float(rec.get("created_at", time.time())) > 24 * 3600):
            qlib.release("agent", rec["id"], OWNER,
                         error="parent inactive after %d parks / 24h: %s" % (_pc, _error_summary(res)),
                         max_attempts=1)
            _alert_auth_once("message %s exhausted parent parks: %s" % (rec["id"], _error_summary(res)),
                             kind="parent")
        else:
            qlib.release("agent", rec["id"], OWNER, error=_error_summary(res),
                         max_attempts=10**9, park_seconds=120, park_count=_pc)
    else:
        qlib.release("agent", rec["id"], OWNER, error=_error_summary(res), max_attempts=3)
    _st = [r.get("state") for r in qlib.read_all("agent") if r.get("id") == rec["id"]]
    if _st and _st[0] == "failed" and not _is_parent_inactive(res):
        _alert_auth_once("message %s exhausted retries: %s" % (rec["id"], _error_summary(res)),
                         kind="auth")
    beat(False, "submit failed: " + _error_summary(res, 160))
    print(json.dumps({"ok": False, "claimed": rec["id"], "error": res}))
    return 1


if __name__ == "__main__":
    sys.exit(main())
