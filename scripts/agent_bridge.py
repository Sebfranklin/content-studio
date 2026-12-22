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


def t3_call(tool, args, timeout=60):
    node = os.environ.get("T3_ACP_MCP_NODE", "")
    if not node:
        return {"ok": False, "error": "T3_ACP_MCP_NODE not set"}
    cmd = [node, "acp-mcp-call", tool, json.dumps(args)]
    envd = dict(os.environ)
    envd["ELECTRON_RUN_AS_NODE"] = "1"
    p = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, env=envd)
    out = (p.stdout or "").strip()
    if not out:
        return {"ok": False, "error": (p.stderr or "")[-300:]}
    try:
        return json.loads(out)
    except Exception:
        return {"ok": p.returncode == 0, "raw": out[-500:]}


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
    rec = qlib.claim("agent", OWNER, lease=90, max_attempts=3)
    if rec is None:
        # Nothing to do. Still beat so /status knows the bridge is alive.
        beat(True, "idle")
        print(json.dumps({"ok": True, "claimed": None}))
        return 0
    # Record that we are about to submit so a crash after the send does not cause
    # the same sentence to be sent a second time on the next tick.
    qlib.mark(rec.get("id"), "submitting", thread, owner=OWNER)
    res = submit(rec.get("text", ""), thread, dry_run=dry)
    ok = bool(res.get("ok")) or bool(res.get("structuredContent"))
    if ok:
        qlib.finish("agent", rec["id"], OWNER, result="submitted")
        beat(True, "submitted " + rec["id"])
        print(json.dumps({"ok": True, "claimed": rec["id"], "submitted": True}))
        return 0
    # Failure: release the lease so the next tick can retry (attempts already bumped);
    # only a record that has spent its attempts becomes terminal failed.
    qlib.release("agent", rec["id"], OWNER, error=json.dumps(res)[:200])
    beat(False, "submit failed: " + json.dumps(res)[:120])
    print(json.dumps({"ok": False, "claimed": rec["id"], "error": res}))
    return 1


if __name__ == "__main__":
    sys.exit(main())
