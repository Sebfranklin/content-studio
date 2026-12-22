#!/usr/bin/env python3
"""bot_server.py - Telegram webhook + cron server for the LEADS pipeline only.

Routes (bound to 127.0.0.1:4321):
  GET/POST /health          -> {"ok": true}
  POST /telegram            -> Telegram webhook (X-Telegram-Bot-Api-Secret-Token)
  POST /cron?slot=leads     -> lead run trigger (X-Cron-Secret)

Content is not handled here. Content runs from @contentworkflow
(content/scripts/content_bot.py) and from the agent chat, both driven by content/scripts/studio.py.
This file keeps the lead card, the leads: callbacks, the Custom flow's
"awaiting" routing and the Mon/Wed lead cron - nothing else.

Secrets live in ~/.dsh/.env and are never printed or committed.
Exit codes: 0 ok, 1 missing config.
"""
import hmac, json, os, sys, threading, traceback
from collections import deque
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse, parse_qs

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)
from bot_lib import (  # noqa: E402
    env, get_brief, get_session, log, save_session, send_msg, tg,
)
import leads_bot  # noqa: E402

CONTENT_POINTER = "This chat is leads only. Content runs from @contentworkflow."
_UPDATE_LOCK = threading.Lock()


def callback_handle(cb, session, brief):
    data = (cb.get("data") or "")[:80]
    tg("answerCallbackQuery", {"callback_query_id": cb.get("id", "")})
    if data.startswith("leads:"):
        leads_bot.handle_callback(data, session, brief)
        return
    # Not a leads callback. Content buttons no longer exist; say so once.
    send_msg(CONTENT_POINTER)


def handle_message(msg, session, brief):
    text = (msg.get("text") or "").strip()
    native = text.lower()

    # The Custom lead flow writes awaiting="leads_custom" via save_session and
    # expects the next typed message here.
    if (session.get("awaiting") or "") == "leads_custom":
        session["awaiting"] = ""
        save_session(session)
        return leads_bot.handle_custom_text(text)

    if native.startswith("/leads import"):
        send_msg("Leads import is not a command here. Use the Lead card buttons (Run / Custom / Retry IG / Stats), or /leads for the card.")
        return
    if native in ("leads", "/leads", "lead", "/start", "/menu") or native.startswith("/leads "):
        return leads_bot.show_card(session)

    if text:
        send_msg(CONTENT_POINTER)
    elif msg.get("photo") or msg.get("voice") or msg.get("audio"):
        send_msg(CONTENT_POINTER)


def handle_update(update):
    # Serialize the get->mutate->save cycle so concurrent webhook threads cannot
    # lose awaiting=leads_custom (session snapshot taken before the lock).
    with _UPDATE_LOCK:
        return _handle_update_locked(update)


def _handle_update_locked(update):
    session = get_session()
    brief = get_brief()
    if "callback_query" in update:
        cb = update["callback_query"]
        chat_id = (cb.get("message") or {}).get("chat", {}).get("id")
        if str(chat_id) != str(env("TELEGRAM_CHAT_ID")):
            return
        callback_handle(cb, session, brief)
    elif "message" in update:
        msg = update["message"]
        if str(msg.get("chat", {}).get("id")) != str(env("TELEGRAM_CHAT_ID")):
            return
        handle_message(msg, session, brief)


def handle_cron(slot):
    slot = (slot or "").strip()
    if slot == "leads":
        res = leads_bot.cron_start()
        return {"ok": bool(res.get("ok")), "slot": slot, "started": bool(res.get("started")),
                "error": res.get("error", "")}
    return {"ok": False, "error": "unknown slot"}


SEEN_PATH = os.path.join(HERE, "..", "state", "leads_seen_updates.jsonl")


def _load_seen():
    ids = []
    try:
        for line in open(SEEN_PATH, encoding="utf-8"):
            line = line.strip()
            if line:
                try: ids.append(json.loads(line)["update_id"])
                except Exception: pass
    except OSError:
        pass
    return ids[-200:]


def _persist_seen(uid):
    try:
        os.makedirs(os.path.dirname(SEEN_PATH), exist_ok=True)
        with open(SEEN_PATH, "a", encoding="utf-8") as f:
            f.write(json.dumps({"update_id": uid}) + "\n")
    except OSError:
        pass


_seen_ids = deque(maxlen=200)
_seen_set = set(_load_seen())
for _u in list(_seen_set):
    _seen_ids.append(_u)
_seen_lock = threading.Lock()
_INFLIGHT = set()


def _seen_update(uid):
    with _seen_lock:
        if uid in _seen_set:
            return True
        if len(_seen_ids) == _seen_ids.maxlen:
            old = _seen_ids.popleft()
            _seen_set.discard(old)
        _seen_ids.append(uid)
        _seen_set.add(uid)
        _persist_seen(uid)
        return False


class Handler(BaseHTTPRequestHandler):
    server_version = "LeadsBot/1.0"

    def log_message(self, fmt, *args):
        log("http " + (fmt % args))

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
        n = min(n, 5 * 1024 * 1024)
        return self.rfile.read(n) if n else b""

    def do_GET(self):
        u = urlparse(self.path)
        if u.path == "/health":
            return self._reply(200, {"ok": True})
        if u.path == "/cron":
            return self.cron(u)
        return self._reply(404, {"ok": False, "error": "not found"})

    def do_POST(self):
        u = urlparse(self.path)
        if u.path == "/health":
            return self._reply(200, {"ok": True})
        if u.path == "/telegram":
            return self.telegram()
        if u.path == "/cron":
            self._body()
            return self.cron(u)
        return self._reply(404, {"ok": False, "error": "not found"})

    def telegram(self):
        want = env("TELEGRAM_WEBHOOK_SECRET", create=True)
        got = self.headers.get("X-Telegram-Bot-Api-Secret-Token", "")
        if not (want and hmac.compare_digest(got, want)):
            return self._reply(401, {"ok": False, "error": "unauthorized"})
        try:
            update = json.loads(self._body().decode() or "{}")
        except Exception:
            return self._reply(400, {"ok": False, "error": "bad json"})
        uid = update.get("update_id")
        with _seen_lock:
            if uid is not None and (uid in _seen_set or uid in _INFLIGHT):
                return self._reply(200, {"ok": True, "duplicate": True})
            if uid is not None:
                _INFLIGHT.add(uid)
        try:
            handle_update(update)
        except Exception:
            with _seen_lock:
                _INFLIGHT.discard(uid)
            log("telegram handler error " + traceback.format_exc().splitlines()[-1][:200])
            return self._reply(500, {"ok": False, "retry": True})
        with _seen_lock:
            _INFLIGHT.discard(uid)
        if uid is not None:
            _seen_update(uid)
        return self._reply(200, {"ok": True})

    def cron(self, u):
        want = env("CRON_SECRET", create=True)
        got = self.headers.get("X-Cron-Secret", "")
        if not (want and hmac.compare_digest(got, want)):
            return self._reply(401, {"ok": False, "error": "unauthorized"})
        slot = (parse_qs(u.query).get("slot") or [""])[0]
        if slot != "leads":
            return self._reply(400, {"ok": False, "error": "unknown slot"})

        try:
            res = handle_cron(slot)
        except Exception:
            log("cron error " + traceback.format_exc().splitlines()[-1][:200])
            return self._reply(500, {"ok": False, "slot": slot, "error": "cron failed"})
        code = 200 if res.get("ok") else 502
        return self._reply(code, {"ok": bool(res.get("ok")), "slot": slot, "result": res})


def main():
    for name in ("TELEGRAM_BOT_TOKEN", "TELEGRAM_CHAT_ID"):
        if not env(name):
            print(json.dumps({"ok": False, "error": f"missing {name} in ~/.dsh/.env"}))
            return 1
    env("TELEGRAM_WEBHOOK_SECRET", create=True)
    env("CRON_SECRET", create=True)
    cmds = [
        {"command": "leads", "description": "Lead gen run, drafts and stats"},
    ]
    r = tg("setMyCommands", {"commands": cmds})
    log("setMyCommands ok=" + str(bool(r.get("ok"))))
    host = os.environ.get("CONTENT_BOT_HOST", "127.0.0.1")
    port = int(os.environ.get("CONTENT_BOT_PORT", "4321"))
    srv = ThreadingHTTPServer((host, port), Handler)
    log(f"listening {host}:{port} (leads only)")
    print(json.dumps({"ok": True, "listening": f"{host}:{port}", "scope": "leads"}), flush=True)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
