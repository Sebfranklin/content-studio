#!/usr/bin/env python3
"""botclient.py - Telegram client for the CONTENT bot only, with a durable outbox.

Usage:
  from botclient import BotClient, outbox_flush
  bot = BotClient()                 # reads TELEGRAM_CONTENT_BOT_TOKEN/CHAT_ID
  bot.send("hello")
  bot.send_photo("/abs/slide-01.png")
  bot.flush()

Why: bot_lib.tg hardcodes the LEADS token, and the old send_msg discarded a 429
and returned None. This client owns the content bot's own credentials, retries
with retry_after on 429, backs off on 5xx, stops on 401/403 and records health.

Exit codes: none, this is a library. CLI: botclient.py flush
"""
import json, os, sys, time, urllib.error, urllib.parse, urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if HERE not in sys.path:
    sys.path.insert(0, HERE)
from state_lib import env, read_json, write_json  # noqa: E402

OUTBOX = os.path.join(ROOT, "state", "outbox.jsonl")
HEALTH = os.path.join(ROOT, "state", "bot_health.json")
API = "https://api.telegram.org/bot%s/%s"


def _outbox_lock_path():
    return OUTBOX + ".lock"


def _append_outbox(rec):
    import fcntl
    os.makedirs(os.path.dirname(OUTBOX), exist_ok=True)
    lockpath = _outbox_lock_path()
    with open(lockpath, "w") as lf:
        fcntl.flock(lf.fileno(), fcntl.LOCK_EX)
        try:
            with open(OUTBOX, "a", encoding="utf-8") as f:
                f.write(json.dumps(rec, ensure_ascii=False) + "\n")
                f.flush(); os.fsync(f.fileno())
        finally:
            fcntl.flock(lf.fileno(), fcntl.LOCK_UN)


def _rewrite_outbox(rows):
    import threading as _th
    tmp = "%s.tmp.%d.%d" % (OUTBOX, os.getpid(), _th.get_ident())
    with open(tmp, "w", encoding="utf-8") as f:
        for _idx, r in enumerate(rows):
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
        f.flush(); os.fsync(f.fileno())
    os.replace(tmp, OUTBOX)


def outbox_read():
    if not os.path.exists(OUTBOX):
        return []
    out = []
    with open(OUTBOX, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                try:
                    out.append(json.loads(line))
                except Exception:
                    pass
    return out


class BotClient:
    def __init__(self, token=None, chat_id=None):
        self.token = token or env("TELEGRAM_CONTENT_BOT_TOKEN")
        self.chat_id = chat_id or env("TELEGRAM_CONTENT_CHAT_ID")
        if not self.token:
            raise RuntimeError("TELEGRAM_CONTENT_BOT_TOKEN missing")
        if not self.chat_id:
            raise RuntimeError("TELEGRAM_CONTENT_CHAT_ID missing")

    def _call(self, method, payload=None, files=None, timeout=30):
        url = API % (self.token, method)
        if files:
            boundary = "----contentbot%s" % int(time.time() * 1000)
            body = b""
            for k, v in (payload or {}).items():
                body += (f"--{boundary}\r\nContent-Disposition: form-data; name=\"{k}\"\r\n\r\n{v}\r\n").encode()
            for k, path in files.items():
                name = os.path.basename(path)
                body += (f"--{boundary}\r\nContent-Disposition: form-data; name=\"{k}\"; filename=\"{name}\"\r\n"
                         f"Content-Type: application/octet-stream\r\n\r\n").encode()
                body += open(path, "rb").read() + b"\r\n"
            body += f"--{boundary}--\r\n".encode()
            req = urllib.request.Request(url, data=body,
                                         headers={"Content-Type": "multipart/form-data; boundary=" + boundary},
                                         method="POST")
        else:
            req = urllib.request.Request(url, data=json.dumps(payload or {}).encode(),
                                         headers={"Content-Type": "application/json"}, method="POST")
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return json.loads(r.read().decode())
        except urllib.error.HTTPError as e:
            try:
                body = e.read().decode()
                data = json.loads(body)
            except Exception:
                data = {"ok": False, "error": "http %s" % e.code}
            data["_http"] = e.code
            return data
        except Exception as e:
            return {"ok": False, "error": str(e)[:200], "_http": 0}

    def enqueue(self, method, payload):
        rec = {"id": "o_%d" % int(time.time() * 1000000), "method": method, "payload": payload,
               "attempts": 0, "next_attempt_at": 0, "last_error": "", "created_at": time.time()}
        _append_outbox(rec)
        return rec

    def send(self, text, parse_mode=None):
        payload = {"chat_id": self.chat_id, "text": str(text)[:4000]}
        if parse_mode:
            payload["parse_mode"] = parse_mode
        return self.enqueue("sendMessage", payload)

    def send_photo(self, path, caption=""):
        payload = {"chat_id": self.chat_id, "caption": caption[:1000]}
        return self.enqueue("sendPhoto", {**payload, "_file": path})

    def flush(self, max_attempts=8):
        """Deliver outbox records. Honours retry_after; stops on token rejection."""
        import fcntl
        lockpath = OUTBOX + ".lock"
        os.makedirs(os.path.dirname(lockpath), exist_ok=True)
        with open(lockpath, "w") as lf:
            fcntl.flock(lf.fileno(), fcntl.LOCK_EX)
            try:
                return self._flush_locked(max_attempts)
            finally:
                fcntl.flock(lf.fileno(), fcntl.LOCK_UN)

    def _flush_locked(self, max_attempts=8):
        rows = outbox_read()
        now = time.time()
        remaining = []
        for _idx, r in enumerate(rows):
            if r.get("state") == "failed":
                remaining.append(r)
                continue
            if r.get("next_attempt_at", 0) > now:
                remaining.append(r)
                continue
            payload = dict(r["payload"])
            path = payload.pop("_file", None)
            files = {"photo": path} if path else None
            res = self._call(r["method"], payload, files=files)
            if res.get("ok"):
                continue
            code = res.get("_http", 0)
            r["attempts"] = r.get("attempts", 0) + 1
            r["last_error"] = str(res.get("error") or res.get("description") or "")[:200]
            if code in (401, 403):
                write_json(HEALTH, {"state": "token_rejected", "at": time.time(), "detail": r["last_error"]})
                if r["attempts"] >= 3:
                    r["state"] = "failed"
                    r["last_error"] = "token rejected (gave up after %d attempts): %s" % (r["attempts"], r["last_error"])
                    remaining.append(r)  # PERSIST failed record; do not delete silently
                else:
                    # Park it: do not retry until a human fixes the token.
                    r["next_attempt_at"] = time.time() + 3600
                    remaining.append(r)
                pending_rest = rows[_idx+1:]
                remaining.extend(pending_rest)
                break
            if code == 429:
                retry_after = 2
                try:
                    retry_after = int((res.get("parameters") or {}).get("retry_after") or 2)
                except Exception:
                    pass
                r["next_attempt_at"] = time.time() + retry_after
                remaining.append(r)
                continue
            if r["attempts"] < max_attempts:
                r["next_attempt_at"] = time.time() + min(300, 5 * (2 ** r["attempts"]))
                remaining.append(r)
            else:
                r["state"] = "failed"
                remaining.append(r)  # persist exhausted record for inspection, do not drop
        _rewrite_outbox(remaining)
        return {"remaining": len(remaining)}


def outbox_flush(bot=None):
    bot = bot or BotClient()
    return bot.flush()


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "flush":
        print(json.dumps(outbox_flush()))
    else:
        print("usage: botclient.py flush")
