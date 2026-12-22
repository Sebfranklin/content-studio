#!/usr/bin/env python3
"""content_bot.py - the content workflow bot (Telegram door B).

Routes (bound to 127.0.0.1:8791):
  GET  /health        -> {"ok": true, "agent": "alive|down"}
  POST /telegram      -> webhook (X-Telegram-Bot-Api-Secret-Token)
CLI:
  content_bot.py say "text"     -> send a line to the content chat
  content_bot.py album <run-id> -> send a run's rendered PNGs + failure line
  content_bot.py flush          -> drain the outbound outbox

Commands (/new /research /hooks /draft /render /posted /status /suggest /prep /help)
run studio.py in-process. Plain sentences are queued for the agent, never run here.
Every inbound update is deduped durably before HTTP 200 is returned.

Exit codes: 0 ok, 1 missing config.
"""
import hashlib, hmac, json, os, sys, threading, time, traceback
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if HERE not in sys.path:
    sys.path.insert(0, HERE)
from state_lib import env, read_json, write_json  # noqa: E402
import botclient  # noqa: E402
import queue as qlib  # noqa: E402
import studio  # noqa: E402

SEEN = os.path.join(ROOT, "state", "seen_updates.jsonl")
AGENT_STATE = os.path.join(ROOT, "state", "agent_session.json")
SEEN_MAX = 5000
_seen_lock = threading.Lock()
_INFLIGHT = set()

HELP = (
    "Content workflow commands:\n"
    "/new <track> <slot> <idea>  - start a run (track: personal|trixel)\n"
    "/research <run-id>\n"
    "/hooks <run-id>\n"
    "/draft <run-id> <hook#>\n"
    "/render <run-id>\n"
    "/posted <run-id>\n"
    "/status\n"
    "/session  - start a new agent session thread\n"
    "/session current  - show the current session thread\n"
    "/suggest <track> <slot>\n"
    "/prep  - today's digest\n"
    "/help\n"
    "Or type a plain sentence and the agent picks it up."
)


def _seen(update_id):
    """Durable dedupe under a file lock. True means already seen."""
    if update_id is None:
        return False
    os.makedirs(os.path.dirname(SEEN), exist_ok=True)
    with open(SEEN, "a+", encoding="utf-8") as f:
        import fcntl
        fcntl.flock(f.fileno(), fcntl.LOCK_EX)
        try:
            f.seek(0)
            rows = []
            for line in f:
                line = line.strip()
                if line:
                    try:
                        rows.append(json.loads(line))
                    except Exception:
                        pass
            if any(r.get("update_id") == update_id for r in rows):
                return True
            rows.append({"update_id": update_id, "ts": time.time()})
            rows = rows[-SEEN_MAX:]
            f.seek(0)
            f.truncate()
            for r in rows:
                f.write(json.dumps(r) + "\n")
            f.flush()
            return False
        finally:
            fcntl.flock(f.fileno(), fcntl.LOCK_UN)


def agent_state():
    s = read_json(AGENT_STATE, {}) or {}
    beat = float(s.get("heartbeat") or 0)
    return "alive" if (time.time() - beat) < 120 else "down"


_STUDIO_LOCK = threading.Lock()


def run_studio(argv):
    """Call studio.py in-process with an argv list; return (code, parsed_json).

    studio.main() reads sys.argv and writes stdout, so two webhook threads would
    otherwise run each other's command. One lock, one command at a time.
    """
    import io, contextlib
    with _STUDIO_LOCK:
        buf = io.StringIO()
        old = sys.argv
        sys.argv = ["studio.py"] + argv
        code = 0
        try:
            with contextlib.redirect_stdout(buf):
                code = studio.main()
        except SystemExit as e:
            code = int(e.code or 0)
        except Exception as e:
            code = 1
            buf.write(json.dumps({"ok": False, "error": str(e)[:300]}))
        finally:
            sys.argv = old
        raw = buf.getvalue().strip()
        try:
            data = json.loads(raw) if raw else {}
        except Exception:
            data = {"ok": code == 0, "raw": raw[-500:]}
        return code, data


def current_thread():
    tf = read_json(os.path.join(ROOT, "state", "agent_thread.json"), {}) or {}
    return tf.get("threadId", "")


def start_session(title=""):
    """Launch a fresh T3 thread and make it the bridge's current session."""
    import agent_bridge
    title = title or ("Content workflow — Telegram session %s" % time.strftime("%Y-%m-%d %H:%M"))
    res = agent_bridge.t3_call("t3_thread_launch", {
        "title": title,
        "message": "New Telegram content session started. Waiting for the next message.",
    })
    sc = res.get("structuredContent") or {}
    tid = sc.get("threadId")
    if not tid:
        return {"ok": False, "error": json.dumps(res)[:200]}
    write_json(os.path.join(ROOT, "state", "agent_thread.json"), {
        "threadId": tid, "title": title, "link": sc.get("link", ""),
        "note": "T3 thread the content bridge hands Telegram sentences to",
        "created_at": time.time(),
    })
    return {"ok": True, "threadId": tid, "link": sc.get("link", ""), "title": title}


def handle_text(text, update_id=None):
    t = text.strip()
    low = t.lower()
    if low.startswith("/session"):
        parts = t.split(None, 2)
        arg = parts[1].lower() if len(parts) > 1 else ""
        if arg in ("current", "show", "status"):
            tid = current_thread()
            return "current session thread: " + (tid or "none (set state/agent_thread.json)")
        title = parts[2] if len(parts) > 2 else ""
        r = start_session(title)
        if not r.get("ok"):
            return "could not start a new session: " + str(r.get("error"))[:200]
        return "new session started: %s\nthread: %s" % (r.get("title"), r.get("threadId"))
    if low.startswith("/help") or low in ("help", "?"):
        return HELP
    if low.startswith("/status"):
        runs = sorted(os.listdir(os.path.join(ROOT, "runs")), reverse=True)[:3] if os.path.isdir(os.path.join(ROOT, "runs")) else []
        pend = len(qlib.pending("agent"))
        return "agent: %s\nqueued for agent: %d\nrecent runs: %s" % (agent_state(), pend, ", ".join(runs) or "none")
    if low.startswith("/new"):
        parts = t.split(None, 3)
        if len(parts) < 4:
            return "usage: /new <personal|trixel> <1|2|3> <idea>  [model=<id>] [[image: brief]]"
        track, slot, idea = parts[1].lower(), parts[2], parts[3]
        # Optional explicit suffixes ONLY (never bare words in an ordinary idea):
        #   "... model=<id>"  or  "... [image: <brief>]"
        model = ""
        import re as _re
        # Either order works: loop twice so "idea model=X [image: Y]" and
        # "idea [image: Y] model=X" both fully extract.
        image_brief = ""
        for _ in range(2):
            im = _re.search(r"\[image:\s*(.+?)\]\s*$", idea)
            if im and not image_brief:
                image_brief = im.group(1).strip()
                idea = idea[:im.start()].rstrip()
            mm = _re.search(r"\bmodel=([A-Za-z0-9._:/-]+)\s*$", idea)
            if mm and not model:
                model = mm.group(1)
                idea = idea[:mm.start()].rstrip()
        argv = ["new", "--track", track, "--slot", slot, "--idea", idea]
        if model:
            argv += ["--model", model]
        if image_brief:
            argv += ["--image", image_brief]
        code, d = run_studio(argv)
        if not d.get("ok"):
            return "failed: " + str(d.get("error", ""))[:200]
        line = "run created: %s" % d.get("run_id")
        if model:
            line += " (model %s)" % model
        if image_brief:
            line += " (image: %s)" % image_brief[:60]
        return line + "\nnext: /hooks %s" % d.get("run_id")
    if low.startswith("/model"):
        import router as _router
        names = sorted(_router.named_routes())
        return ("named routes: " + (", ".join(names) or "none") +
                "\nper run: /new <track> <slot> <idea> model=<id> [image: brief]"
                "\nproviders: tokenharbor (100+ models, e.g. tokenharbor/claude-sonnet-5.5)"
                "\nsail: deepseek-v4.1-flash-asap|balanced|flex")
    if low.startswith("/research"):
        parts = t.split(None, 1)
        if len(parts) < 2:
            return "usage: /research <run-id>"
        code, d = run_studio(["research", parts[1].strip()])
        return json.dumps(d, ensure_ascii=False)[:1200]
    if low.startswith("/hooks"):
        parts = t.split(None, 1)
        if len(parts) < 2:
            return "usage: /hooks <run-id>"
        code, d = run_studio(["hooks", parts[1].strip()])
        hs = d.get("hooks") or []
        lines = [f"{i+1}. {h.get('hook', '')}" for i, h in enumerate(hs)] or [json.dumps(d)[:400]]
        return "hooks for %s:\n%s\nnext: /draft %s <number>" % (parts[1].strip(), "\n".join(lines), parts[1].strip())
    if low.startswith("/draft"):
        parts = t.split(None, 2)
        if len(parts) < 3:
            return "usage: /draft <run-id> <hook#>"
        code, d = run_studio(["draft", parts[1].strip(), "--hook", parts[2].strip()])
        if not d.get("ok"):
            return "draft failed: " + json.dumps(d, ensure_ascii=False)[:400]
        return "draft ok for %s (qa passed). next: /render %s" % (parts[1].strip(), parts[1].strip())
    if low.startswith("/render"):
        parts = t.split(None, 1)
        if len(parts) < 2:
            return "usage: /render <run-id>"
        rid = parts[1].strip()
        code, d = run_studio(["render", rid])
        if not d.get("ok"):
            return "render failed: " + json.dumps(d, ensure_ascii=False)[:400]
        return "render ok: %d file(s)%s. next: /posted %s" % (
            len(d.get("files") or []),
            " (partial: %d failure(s))" % len(d.get("failures") or []) if d.get("failures") else "",
            rid)
    if low.startswith("/posted"):
        parts = t.split(None, 1)
        if len(parts) < 2:
            return "usage: /posted <run-id>"
        code, d = run_studio(["posted", parts[1].strip()])
        return ("posted and backed up: %s" % parts[1].strip()) if d.get("ok") else json.dumps(d)[:400]
    if low.startswith("/suggest"):
        parts = t.split(None, 2)
        if len(parts) < 3:
            return "usage: /suggest <track> <slot>"
        code, d = run_studio(["suggest", parts[1].lower(), parts[2].strip()])
        return "\n".join(d.get("suggestions") or []) or json.dumps(d)[:300]
    if low.startswith("/prep"):
        code, d = run_studio(["prep"])
        return (d.get("digest") or json.dumps(d)[:400])
    # Plain sentence: hand it to the agent, do not run anything.
    idem = ("update:%s" % update_id) if update_id is not None else None
    rec = qlib.enqueue("agent", {"text": t, "chat_id": env("TELEGRAM_CONTENT_CHAT_ID")}, idem=idem)
    return "queued for the agent (%s). agent: %s" % (rec["id"], agent_state())


def handle_update(update):
    if "edited_message" in update:
        return
    msg = update.get("message") or {}
    chat = (msg.get("chat") or {})
    if str(chat.get("id")) != str(env("TELEGRAM_CONTENT_CHAT_ID")):
        return
    text = (msg.get("text") or "").strip()
    if not text:
        return
    bot = botclient.BotClient()
    reply = handle_text(text, update.get("update_id"))
    bot.send(reply)
    bot.flush()


class Handler(BaseHTTPRequestHandler):
    server_version = "ContentBot/1.0"

    def log_message(self, fmt, *args):
        try:
            with open(os.path.join(ROOT, "state", "content_bot.log"), "a", encoding="utf-8") as f:
                f.write("%s %s\n" % (time.strftime("%FT%TZ", time.gmtime()), fmt % args))
        except Exception:
            pass

    def _reply(self, code, obj):
        body = json.dumps(obj, ensure_ascii=False).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _body(self):
        try:
            n = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            n = 0
        return self.rfile.read(min(n, 5 * 1024 * 1024)) if n else b""

    def do_GET(self):
        if urlparse(self.path).path == "/health":
            return self._reply(200, {"ok": True, "agent": agent_state()})
        return self._reply(404, {"ok": False, "error": "not found"})

    def do_POST(self):
        u = urlparse(self.path)
        if u.path == "/health":
            return self._reply(200, {"ok": True, "agent": agent_state()})
        if u.path != "/telegram":
            return self._reply(404, {"ok": False, "error": "not found"})
        want = env("TELEGRAM_CONTENT_WEBHOOK_SECRET", create=False)
        if not want:
            return self._reply(503, {"ok": False, "error": "webhook secret not configured"})
        got = self.headers.get("X-Telegram-Bot-Api-Secret-Token", "")
        if not (want and hmac.compare_digest(got, want)):
            return self._reply(401, {"ok": False, "error": "unauthorized"})
        try:
            update = json.loads(self._body().decode() or "{}")
        except Exception:
            return self._reply(400, {"ok": False, "error": "bad json"})
        uid = update.get("update_id")
        with _seen_lock:
            _already = False
            try:
                _seen_rows = [json.loads(l) for l in open(SEEN, encoding="utf-8") if l.strip()] if os.path.exists(SEEN) else []
                _already = any(r.get("update_id") == uid for r in _seen_rows) or uid in _INFLIGHT
            except Exception:
                _already = uid in _INFLIGHT
            if _already:
                return self._reply(200, {"ok": True, "duplicate": True})
            if uid is not None:
                _INFLIGHT.add(uid)
        # Mark the update processed BEFORE running side effects so a webhook
        # retry after HTTP 500 cannot re-execute /draft, /render, etc.
        _seen(uid)
        try:
            handle_update(update)
        except Exception:
            try:
                with open(os.path.join(ROOT, "state", "content_bot.log"), "a", encoding="utf-8") as f:
                    f.write("handler error " + traceback.format_exc().splitlines()[-1][:200] + "\n")
            except Exception:
                pass
            with _seen_lock:
                _INFLIGHT.discard(uid)
            return self._reply(500, {"ok": False, "retry": False})
        with _seen_lock:
            _INFLIGHT.discard(uid)
        return self._reply(200, {"ok": True})


def cli():
    args = sys.argv[1:]
    bot = botclient.BotClient()
    if not args:
        print("usage: content_bot.py say <text> | album <run-id> | flush")
        return 2
    if args[0] == "say":
        bot.send(" ".join(args[1:]))
        print(json.dumps(bot.flush()))
        return 0
    if args[0] == "album":
        rid = args[1]
        rdir = os.path.join(ROOT, "runs", rid)
        man = read_json(os.path.join(rdir, "render_manifest.json"), {}) or {}
        files = [o["png"] for o in (man.get("outputs") or []) if os.path.isfile(o.get("png", ""))]
        for p in files:
            bot.send_photo(p)
        if man.get("failures"):
            bot.send("render failures for %s: %s" % (rid, "; ".join(man["failures"])[:500]))
        print(json.dumps(bot.flush()))
        return 0
    if args[0] == "flush":
        print(json.dumps(bot.flush()))
        return 0
    return 2


def serve():
    for name in ("TELEGRAM_CONTENT_BOT_TOKEN", "TELEGRAM_CONTENT_CHAT_ID"):
        if not env(name):
            print(json.dumps({"ok": False, "error": "missing %s" % name}))
            return 1
    if not env("TELEGRAM_CONTENT_WEBHOOK_SECRET", create=False):
        print(json.dumps({"ok": False, "error": "missing TELEGRAM_CONTENT_WEBHOOK_SECRET"}))
        return 1
    host = os.environ.get("CONTENT_WEBHOOK_HOST", "127.0.0.1")
    port = int(os.environ.get("CONTENT_WEBHOOK_PORT", "8791"))
    srv = ThreadingHTTPServer((host, port), Handler)
    print(json.dumps({"ok": True, "listening": "%s:%s" % (host, port), "scope": "content"}), flush=True)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    return 0


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] not in ("serve",):
        sys.exit(cli())
    sys.exit(serve())
