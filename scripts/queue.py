#!/usr/bin/env python3
"""queue.py - durable JSONL queues with flock, leases and idempotency.

Usage:
  from queue import enqueue, claim, renew, finish, fail, pending, read_all
  enqueue("agent", {"text": "..."}, idem="update:123")
  rec = claim("agent", owner="session-1", lease=90)

Why: two agent sessions (or a fallback command plus an agent) must never run the
same message twice, and a dead owner's message must not vanish. Every mutation
takes an exclusive flock on the queue file; the claim writes a lease that expires.

Exit codes: none, this is a library.
"""
import fcntl, json, os, time, uuid

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
STATE = os.path.join(ROOT, "state")


def qpath(name):
    return os.path.join(STATE, "queue-%s.jsonl" % name)


def lockpath(name):
    # Accept either a queue NAME ("agent") or a full path; never double-wrap.
    name = str(name)
    if name.endswith(".jsonl") or "/" in name:
        return name + ".lock"
    return qpath(name) + ".lock"


class _Locked:
    """Lock on a stable .lock file. Queue file itself is replaced atomically.

    queue.py previously locked the data file and replaced it, losing the lock.
    Locking a sibling file whose inode never changes keeps mutual exclusion
    across atomic replacement. Caller already holds it when calling _rewrite.
    """
    def __init__(self, path):
        self.data_path = str(path)
        self.lock_path = lockpath(self.data_path)
        self.fh = None
        self.lfh = None

    def __enter__(self):
        os.makedirs(os.path.dirname(self.data_path) or ".", exist_ok=True)
        os.makedirs(os.path.dirname(self.lock_path) or ".", exist_ok=True)
        self.lfh = open(self.lock_path, "a+", encoding="utf-8")
        fcntl.flock(self.lfh.fileno(), fcntl.LOCK_EX)
        self.fh = open(self.data_path, "a+", encoding="utf-8")
        return self.fh

    def __exit__(self, *exc):
        try:
            if self.fh is not None:
                self.fh.close()
        finally:
            try:
                fcntl.flock(self.lfh.fileno(), fcntl.LOCK_UN)
            finally:
                self.lfh.close()


def read_all(name):
    p = qpath(name)
    if not os.path.exists(p):
        return []
    out = []
    with open(p, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                try:
                    out.append(json.loads(line))
                except Exception:
                    pass
    return out


def _rewrite(name, rows):
    """Atomic rewrite: unique tmp + fsync + os.replace. Lock is on lockpath()."""
    import threading as _th
    p = qpath(name)
    tmp = "%s.tmp.%d.%d" % (p, os.getpid(), _th.get_ident())
    with open(tmp, "w", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
        f.flush(); os.fsync(f.fileno())
    os.replace(tmp, p)
    try:
        dfd = os.open(os.path.dirname(p) or ".", os.O_RDONLY)
        try: os.fsync(dfd)
        finally: os.close(dfd)
    except OSError:
        pass


def enqueue(name, payload, idem=None):
    """Append a queued record. Same idem returns the existing record (no duplicate)."""
    with _Locked(qpath(name)) as fh:
        rows = read_all(name)
        if idem:
            for r in rows:
                if r.get("idempotency_key") == idem:
                    return r
        rec = dict(payload)
        rec.update({
            "id": "q_" + uuid.uuid4().hex[:10],
            "created_at": time.time(),
            "state": "queued",
            "owner": "",
            "lease_until": 0,
            "attempts": 0,
            "idempotency_key": idem or "",
        })
        fh.seek(0, os.SEEK_END)
        fh.write(json.dumps(rec, ensure_ascii=False) + "\n")
        fh.flush()
        os.fsync(fh.fileno())
        return rec


def claim(name, owner, lease=90, max_attempts=3):
    """Claim the oldest queued or expired-lease record. Returns it or None."""
    now = time.time()
    with _Locked(qpath(name)) as fh:
        rows = read_all(name)
        chosen = None
        for r in rows:
            if r.get("state") == "submitting":
                # Previous owner may have died mid-send. Do NOT assume delivered:
                # expire back to queued so it is retried (duplicate risk beats loss).
                if r.get("lease_until", 0) < now:
                    if r.get("attempts", 0) >= max_attempts:
                        r["state"] = "failed"; r["lease_until"] = 0
                        r["error"] = "submit attempts exhausted"
                        _rewrite(name, rows)
                        continue
                    r["state"] = "queued"; r["owner"] = ""; r["lease_until"] = 0
                    r["error"] = "submit lease expired; returned to queued"
                    chosen = r; break
                continue
            if r.get("state") == "queued":
                if r.get("next_attempt_at", 0) > now: continue
                chosen = r
                break
            if r.get("state") == "claimed" and r.get("lease_until", 0) < now:
                if r.get("attempts", 0) >= max_attempts:
                    r["state"] = "failed"; r["lease_until"] = 0
                    r["error"] = "attempts exhausted"
                    _rewrite(name, rows)
                    continue
                chosen = r
                break
        if chosen is None:
            return None
        chosen["state"] = "claimed"
        chosen["owner"] = owner
        chosen["lease_until"] = now + lease
        chosen["attempts"] = chosen.get("attempts", 0) + 1
        _rewrite(name, rows)
        return chosen


def renew(name, rec_id, owner, lease=90):
    with _Locked(qpath(name)) as fh:
        rows = read_all(name)
        for r in rows:
            if r.get("id") == rec_id and r.get("owner") == owner and r.get("state") == "claimed":
                r["lease_until"] = time.time() + lease
                _rewrite(name, rows)
                return True
    return False


def finish(name, rec_id, owner, result=""):
    with _Locked(qpath(name)) as fh:
        rows = read_all(name)
        for r in rows:
            if r.get("id") == rec_id and r.get("owner") == owner:
                r["state"] = "done"
                r["lease_until"] = 0
                r["result"] = str(result)[:500]
                _rewrite(name, rows)
                return True
    return False


def release(name, rec_id, owner, error="", max_attempts=3, park_seconds=0, park_count=None):
    """Return a claimed record to queued (retryable), unless it has spent its attempts."""
    with _Locked(qpath(name)) as fh:
        rows = read_all(name)
        for r in rows:
            if r.get("id") == rec_id and r.get("owner") == owner:
                if park_seconds and park_seconds > 0:
                    r["state"] = "queued"; r["owner"] = ""; r["lease_until"] = 0
                    r["next_attempt_at"] = time.time() + park_seconds
                    if park_count is not None:
                        r["park_count"] = park_count
                elif r.get("attempts", 0) >= max_attempts:
                    r["state"] = "failed"
                else:
                    r["state"] = "queued"
                    r["owner"] = ""
                    r["lease_until"] = 0
                r["error"] = str(error)[:500]
                _rewrite(name, rows)
                return True
    return False


def fail(name, rec_id, owner, error=""):
    with _Locked(qpath(name)) as fh:
        rows = read_all(name)
        for r in rows:
            if r.get("id") == rec_id and r.get("owner") == owner:
                r["state"] = "failed"
                r["lease_until"] = 0
                r["error"] = str(error)[:500]
                _rewrite(name, rows)
                return True
    return False


def mark(rec_id, state, detail="", owner=None):
    """Mark a record in place (e.g. 'submitting') under the queue lock."""
    name = "agent"
    with _Locked(qpath(name)) as fh:
        rows = read_all(name)
        for r in rows:
            if r.get("id") == rec_id:
                r["state"] = state
                if owner:
                    r["owner"] = owner
                r["lease_until"] = time.time() + 90
                if detail:
                    r["detail"] = str(detail)[:200]
                _rewrite(name, rows)
                return True
    return False


def pending(name):
    return [r for r in read_all(name) if r.get("state") in ("queued", "claimed", "submitting")]
