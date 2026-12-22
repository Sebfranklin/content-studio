#!/usr/bin/env python3
"""leads_bot.py - Telegram /leads card, background lead runs, brief card and exports.

Wires into content-bot without touching its content workflows. R-003: drafts are
only delivered for review; this module never sends WhatsApp or email.
"""
import html as _html
import json
import os
import re
import subprocess
import sys
import threading
import time
from datetime import date
from pathlib import Path

from bot_lib import (
    ROOT, clear_panel, edit_msg, env, get_brief, get_session, log, read_json,
    save_session, send_document, send_msg, tg, write_json,
)

LEADS_DIR = Path("/data/home/workflow/trixeltech/leads")
if str(LEADS_DIR) not in sys.path:
    sys.path.insert(0, str(LEADS_DIR))
from lead_common import lock_is_active  # noqa: E402

PY = "/data/home/.venvs/leadgen/bin/python3"
MASTER = LEADS_DIR / "leads_master.csv"
RUNS = LEADS_DIR / "runs"
UI_STATE = os.path.join(ROOT, "state", "leads_ui.json")
ACTIVE_THREAD = None
_ACTIVE_LOCK = threading.Lock()

CITY_WORDS = [
    "Lagos", "Abuja", "Ibadan", "Port Harcourt", "Kano", "Kaduna", "Benin City",
    "Enugu", "Owerri", "Abeokuta", "Jos", "Ilorin", "Asaba", "Warri",
    "London", "Houston", "Toronto", "Dubai", "Accra", "Nairobi",
]


def today():
    return date.today().isoformat()


def _master_rows():
    import csv
    if not MASTER.exists():
        return []
    with open(MASTER, newline="", encoding="utf-8-sig") as fh:
        return list(csv.DictReader(fh))


def _ui():
    d = read_json(UI_STATE, {})
    return d if isinstance(d, dict) else {}


def _save_ui(d):
    write_json(UI_STATE, d)


def _clear_old_panel(keep=None):
    old = _ui().get("panel_msg_id")
    if old and str(old) != str(keep):
        tg("editMessageReplyMarkup", {"chat_id": env("TELEGRAM_CHAT_ID"),
                                      "message_id": old,
                                      "reply_markup": {"inline_keyboard": []}})


def _send_card(text, kb=None, store=True):
    payload = {"chat_id": env("TELEGRAM_CHAT_ID"), "text": text[:4000], "parse_mode": "HTML"}
    if kb:
        payload["reply_markup"] = kb
    r = tg("sendMessage", payload)
    if not r.get("ok"):
        return None
    mid = r["result"]["message_id"]
    _clear_old_panel(mid)
    if store:
        st = _ui()
        st["panel_msg_id"] = mid
        _save_ui(st)
    return mid


def _btn(text, data):
    return {"text": text, "callback_data": data}


def card_keyboard():
    return {"inline_keyboard": [
        [_btn("Run 200 Auto", "leads:run200"), _btn("Run 20 Test", "leads:run20"),
         _btn("Custom", "leads:custom")],
        [_btn("Retry IG (<=45)", "leads:retryig"), _btn("Lead Stats", "leads:stats"),
         _btn("Latest Drafts", "leads:drafts")],
    ]}


def show_card(session=None):
    rows = _master_rows()
    st = _ui()
    last = st.get("last_result") or {}
    lines = ["<b>Lead Gen</b>",
             f"Master: {len(rows)} rows · 28 cols",
             "Run discovery + flex analysis + review drafts."]
    if last:
        lines.append(f"Last: {last.get('new_added', 0)}/{last.get('target', 0)} new · "
                     f"{last.get('date', '')} · drafts {last.get('drafts_pass', 0)}")
    return _send_card("\n".join(lines), card_keyboard())


def parse_custom(text):
    tokens = (text or "").strip().split()
    count = 20
    if tokens and tokens[-1].isdigit():
        count = max(1, min(500, int(tokens[-1])))
        tokens = tokens[:-1]
    if not tokens:
        return 20, "", ""
    city, niche = "", ""
    remaining = list(tokens)
    low_tokens = [t.lower() for t in remaining]
    for c in sorted(CITY_WORDS, key=len, reverse=True):
        c_tokens = c.lower().split()
        n = len(c_tokens)
        found_at = None
        for i in range(0, len(low_tokens) - n + 1):
            if low_tokens[i:i + n] == c_tokens:
                found_at = i
                break
        if found_at is not None:
            city = c
            remaining = remaining[:found_at] + remaining[found_at + n:]
            break
    if city:
        niche = " ".join(remaining).strip()
    else:
        city = remaining[0] if remaining else ""
        niche = " ".join(remaining[1:]).strip()
    return count, city, niche


def _usage_snapshot(day):
    p = RUNS / day / "analyze_usage.json"
    d = read_json(str(p), {}) if p.exists() else {}
    return d if isinstance(d, dict) else {}


def _usage_delta(after, before):
    keys = ("calls", "prompt_tokens", "cached_tokens", "completion_tokens", "latency_ms_total")
    return {k: max(0, int(after.get(k, 0) or 0) - int(before.get(k, 0) or 0)) for k in keys}


def _parse_last_json(text):
    # Find balanced JSON objects from the end.
    idx = text.rfind("\n{")
    starts = [i + 1 for i in range(len(text)) if text.startswith("{", i)]
    for start in reversed(starts):
        try:
            obj, _ = json.JSONDecoder().raw_decode(text[start:])
            if isinstance(obj, dict):
                return obj
        except Exception:
            continue
    return {}


def _worker(cmd, target, start_mid, before_ids, usage_before, day, city="", niche=""):
    global ACTIVE_THREAD
    run_dir = RUNS / day
    run_dir.mkdir(parents=True, exist_ok=True)
    log_path = run_dir / "bot_lead_run.log"
    try:
        with open(log_path, "a", encoding="utf-8") as lf:
            lf.write(f"\n--- leads_bot start {time.strftime('%Y-%m-%d %H:%M:%S')} ---\n")
            lf.flush()
            import os as _os
            proc = subprocess.Popen(cmd, cwd=str(LEADS_DIR), stdout=lf,
                                    stderr=subprocess.STDOUT, text=True,
                                    start_new_session=True)
            last_prog = 0
            _started = time.time()
            _TIMEOUT = 3600
            state_path = run_dir / "state.json"
            while proc.poll() is None:
                if time.time() - _started > _TIMEOUT:
                    # Graceful stop first so lead_run can flush pending rows; never SIGKILL mid-write.
                    try:
                        import signal as _sig, os as _os2
                        _os2.killpg(proc.pid, _sig.SIGTERM)
                    except Exception:
                        try: proc.terminate()
                        except Exception: pass
                    try:
                        proc.wait(timeout=25)
                    except Exception:
                        try:
                            import signal as _sig2, os as _os3
                            _os3.killpg(proc.pid, _sig2.SIGKILL)
                        except Exception:
                            try: proc.kill()
                            except Exception: pass
                        try: proc.wait(timeout=10)
                        except Exception: pass
                    break
                time.sleep(2)
                st = read_json(str(state_path), {}) or {}
                n = int(st.get("new_added") or 0)
                if n >= last_prog + 40:
                    last_prog = n
                    edit_msg(start_mid,
                             f"Lead run progress · {n}/{target} new · "
                             f"dups {st.get('dups_skipped', 0)}")
            rc = proc.returncode
        state = read_json(str(state_path), {}) or {}
        rows = _master_rows()
        new_rows = [r for r in rows if r.get("lead_id") not in before_ids]
        tiers = {"A": 0, "B": 0, "C": 0}
        for r in new_rows:
            t = (r.get("tier") or "").upper()
            if t in tiers:
                tiers[t] += 1
        usage_after = _usage_snapshot(day)
        ud = _usage_delta(usage_after, usage_before)
        sources = state.get("sources_used") or {}
        src = {
            "tinyfish": sources.get("tinyfish_free_search", 0),
            "osm": sources.get("osm_overpass_free", 0),
            "serper": sources.get("serper_places", 0) + sources.get("serper_search", 0),
            "exa": sources.get("exa_highlights", 0),
        }
        new_added = int(state.get("new_added") or len(new_rows))
        dups = int(state.get("dups_skipped") or 0)
        ig_pending = int(state.get("ig_pending") or 0)
        errs = int(state.get("errors") or 0) + len(usage_after.get("errors") or [])
        drafts_pass = int(usage_after.get("drafts_pass") or 0)
        draft_path = RUNS / day / "drafts_review.csv"
        if draft_path.exists():
            try:
                import csv as _csv
                with open(draft_path, newline="", encoding="utf-8") as fh:
                    drafts_pass = sum(1 for d in _csv.DictReader(fh) if d.get("check_pass") == "yes")
            except Exception:
                pass
        cols = len(rows[0].keys()) if rows else 28
        stopped = new_added < target
        edit_msg(start_mid, f"Lead run finished · {new_added}/{target} new · {len(new_rows)} rows added")
        lines = [
            f"<b>Lead Brief · {day}</b>",
            f"New: {new_added}/{target} · dups skipped: {dups}",
            f"Tiers: A {tiers['A']} / B {tiers['B']} / C {tiers['C']}",
            f"ig_pending: {ig_pending} · errors: {errs}",
            f"Sources: tinyfish {src['tinyfish']} · osm {src['osm']} · serper {src['serper']} · exa {src['exa']}",
            f"Drafts: {drafts_pass} pass · Sail {usage_after.get('tier', 'flex')}: "
            f"{ud['prompt_tokens']}p/{ud['cached_tokens']}c/{ud['completion_tokens']}o · "
            f"{int(ud['latency_ms_total'] / 1000)}s · {ud['calls']} calls",
            f"Master: {len(rows)} rows · {cols} cols",
        ]
        if rc != 0:
            lines.append(f"Exit code {rc} · see {log_path.name}")
        kb_rows = [
            [_btn("Top 10", "leads:top10"), _btn("Drafts CSV", "leads:draftscsv"),
             _btn("Master Stats", "leads:master")],
            ([_btn("Resume", "leads:resume")] if stopped else []) +
            [_btn("Retry IG", "leads:retryig"), _btn("Leads", "leads:card")],
        ]
        mid = _send_card("\n".join(lines), {"inline_keyboard": kb_rows})
        st = _ui()
        st["last_result"] = {"date": day, "target": target, "new_added": new_added,
                             "dups_skipped": dups, "drafts_pass": drafts_pass,
                             "stopped": stopped, "city": city, "niche": niche}
        _save_ui(st)
        log(f"leads run done new={new_added} target={target} rc={rc}")
    except Exception as exc:
        log("leads worker error " + str(exc)[:180])
        edit_msg(start_mid, "Lead run failed — see runs log.")
        send_msg("Lead run failed: " + str(exc)[:160])
    finally:
        with _ACTIVE_LOCK:
            ACTIVE_THREAD = None


_RESERVED = object()


def _active_busy():
    a = ACTIVE_THREAD
    if a is _RESERVED:
        return True
    return a is not None and hasattr(a, "is_alive") and a.is_alive()


def launch_run(target=200, city="", niche="", analyze=True, drafts=True, resume=False, source="button"):
    global ACTIVE_THREAD
    with _ACTIVE_LOCK:
        if _active_busy():
            send_msg("Lead run already active — wait for it to finish.")
            return {"ok": False, "error": "Lead run already active"}
        info = lock_is_active()
        if info:
            send_msg(f"Lead run already active ({info.get('owner', 'run')}) — wait for it to finish.")
            return {"ok": False, "error": "Lead run already active"}
        ACTIVE_THREAD = _RESERVED
    try:
        return _launch_run_locked(target, city, niche, analyze, drafts, resume, source)
    except Exception as exc:
        with _ACTIVE_LOCK:
            if ACTIVE_THREAD is _RESERVED:
                ACTIVE_THREAD = None
        raise


def _launch_run_locked(target, city, niche, analyze, drafts, resume, source):
    day = today()
    before_ids = {r.get("lead_id") for r in _master_rows()}
    usage_before = _usage_snapshot(day)
    label = f"{city} {niche}".strip() or "rotating NG cities/niches"
    start_text = f"Lead run started · target {target} · {label}" + (" · resume" if resume else "")
    start_mid = send_msg(start_text)
    cmd = [PY, str(LEADS_DIR / "lead_run.py")]
    if resume:
        cmd.append("--resume")
        if target:
            cmd += ["--target", str(target)]
    else:
        cmd += ["--target", str(target)]
    if city:
        cmd += ["--city", city]
    if niche:
        cmd += ["--niche", niche]
    if analyze:
        cmd.append("--analyze")
    if drafts and analyze:
        cmd.append("--with-drafts")
    with _ACTIVE_LOCK:
        th = threading.Thread(target=_worker,
                              args=(cmd, target, start_mid, before_ids, usage_before, day, city, niche),
                              daemon=True)
        ACTIVE_THREAD = th
        th.start()
    log(f"leads run launched source={source} target={target} city={city} niche={niche}")
    return {"ok": True, "started": True, "target": target}


def _retry_worker(day, start_mid):
    global ACTIVE_THREAD
    try:
        cmd = [PY, str(LEADS_DIR / "lead_analyze.py"), "--retry-ig", "--run-date", day]
        r = subprocess.run(cmd, cwd=str(LEADS_DIR), capture_output=True, text=True, timeout=600)
        out = _parse_last_json(r.stdout or "")
        attempted = out.get("ig_attempted", 0)
        cleared = out.get("ig_cleared", 0)
        edit_msg(start_mid, f"IG retry done · attempted {attempted} · cleared {cleared}")
        log(f"ig retry attempted={attempted} cleared={cleared} rc={r.returncode}")
    except Exception as exc:
        edit_msg(start_mid, "IG retry failed — see log.")
        log("ig retry error " + str(exc)[:160])
    finally:
        with _ACTIVE_LOCK:
            ACTIVE_THREAD = None


def launch_retry_ig():
    global ACTIVE_THREAD
    with _ACTIVE_LOCK:
        if _active_busy():
            send_msg("Lead run already active — wait for it to finish.")
            return {"ok": False, "error": "Lead run already active"}
        info = lock_is_active()
        if info:
            send_msg("Lead run already active — wait for it to finish.")
            return {"ok": False, "error": "Lead run already active"}
        ACTIVE_THREAD = _RESERVED
    try:
        return _launch_retry_locked()
    except Exception:
        with _ACTIVE_LOCK:
            if ACTIVE_THREAD is _RESERVED:
                ACTIVE_THREAD = None
        raise


def _launch_retry_locked():
    day = today()
    mid = send_msg("Retry IG started · up to 45 pending profiles")
    with _ACTIVE_LOCK:
        th = threading.Thread(target=_retry_worker, args=(day, mid), daemon=True)
        ACTIVE_THREAD = th
        th.start()
    return {"ok": True, "started": True}


def send_stats(title="Lead Stats"):
    rows = _master_rows()
    ids = [r.get("lead_id") for r in rows]
    tiers = {"A": 0, "B": 0, "C": 0}
    statuses = {}
    ig_pending = draft_ready = missing_notes = 0
    for r in rows:
        t = (r.get("tier") or "").upper()
        if t in tiers:
            tiers[t] += 1
        s = r.get("status") or "new"
        statuses[s] = statuses.get(s, 0) + 1
        if "ig_pending" in (r.get("faults") or ""):
            ig_pending += 1
        if (r.get("draft_ready") or "") == "yes":
            draft_ready += 1
        if not (r.get("pain_notes") or "").startswith("Observed:"):
            missing_notes += 1
    dates = [r.get("run_date") for r in rows if (r.get("run_date") or "").strip()]
    latest = max(dates) if dates else "none"
    status_line = " · ".join(f"{k} {v}" for k, v in sorted(statuses.items(), key=lambda x: -x[1])[:5])
    lines = [
        f"<b>{title}</b>",
        f"Rows: {len(rows)} · unique IDs: {len(set(ids))} · cols: {len(rows[0]) if rows else 0}",
        f"Tiers: A {tiers['A']} / B {tiers['B']} / C {tiers['C']}",
        f"Status: {status_line}",
        f"Latest run: {latest} · draft_ready: {draft_ready}",
        f"ig_pending: {ig_pending} · missing observed notes: {missing_notes}",
    ]
    kb = {"inline_keyboard": [
        [_btn("Latest Drafts", "leads:drafts"), _btn("Top 10", "leads:top10")],
        [_btn("Retry IG (<=45)", "leads:retryig"), _btn("Leads", "leads:card")],
    ]}
    return _send_card("\n".join(lines), kb)


def latest_drafts_path():
    files = sorted(RUNS.glob("*/drafts_review.csv"), key=lambda p: p.stat().st_mtime, reverse=True)
    return files[0] if files else None


def send_latest_drafts():
    p = latest_drafts_path()
    if not p:
        send_msg("No drafts_review.csv yet.")
        return {"ok": False}
    try:
        import csv
        with open(p, newline="", encoding="utf-8") as fh:
            n = sum(1 for _ in csv.DictReader(fh))
    except Exception:
        n = 0
    r = send_document(str(p), f"Drafts review · {p.parent.name} · {n} rows")
    if not r.get("ok"):
        send_msg("Drafts CSV send failed: " + str(r.get("error", ""))[:120])
    return r


def send_top10():
    rows = _master_rows()
    if not rows:
        send_msg("Master is empty.")
        return None
    dates = [r.get("run_date") for r in rows if (r.get("run_date") or "").strip()]
    latest = max(dates) if dates else ""
    pool = [r for r in rows if latest and r.get("run_date") == latest] or rows
    def sc(r):
        try:
            return int(float(r.get("score") or 0))
        except ValueError:
            return 0
    pool = sorted(pool, key=sc, reverse=True)[:10]
    lines = [f"<b>Top 10 · {latest or 'master'}</b>"]
    for i, r in enumerate(pool, 1):
        fault = (r.get("faults") or "").split(";")[0].strip() or "none"
        if len(fault) > 34:
            fault = fault[:31] + "..."
        svc = r.get("suggested_service") or "-"
        name = _html.escape((r.get("name") or "?")[:32])
        lines.append(f"{i}. {name} · {_html.escape(str(r.get('city', '')))} · "
                     f"{_html.escape(str(r.get('tier', '')))}/{_html.escape(str(r.get('score', '')))}"
                     f" · {_html.escape(fault)} · {_html.escape(str(svc))}")
    kb = {"inline_keyboard": [
        [_btn("Drafts CSV", "leads:draftscsv"), _btn("Master Stats", "leads:master")],
        [_btn("Leads", "leads:card"), _btn("Retry IG", "leads:retryig")],
    ]}
    return _send_card("\n".join(lines), kb)


def handle_callback(data, session=None, brief=None):
    action = data.split(":", 1)[1] if ":" in data else ""
    if action == "run200":
        launch_run(target=200, analyze=True, drafts=True, source="button")
    elif action == "run20":
        launch_run(target=20, analyze=True, drafts=True, source="button")
    elif action == "custom":
        if session is None:
            session = get_session()
        session["awaiting"] = "leads_custom"
        save_session(session)
        send_msg("Send city, niche and count — e.g. Abuja dental 15")
    elif action == "retryig":
        launch_retry_ig()
    elif action == "stats":
        send_stats("Lead Stats")
    elif action == "master":
        send_stats("Master Stats")
    elif action in ("drafts", "draftscsv"):
        send_latest_drafts()
    elif action == "top10":
        send_top10()
    elif action == "card":
        show_card(session)
    elif action == "resume":
        st = _ui().get("last_result") or {}
        target = int(st.get("target") or 20)
        launch_run(target=target, city=st.get("city", ""), niche=st.get("niche", ""),
                   analyze=True, drafts=True, resume=True, source="resume")
    return True


def handle_custom_text(text):
    count, city, niche = parse_custom(text)
    return launch_run(target=count, city=city, niche=niche, analyze=True, drafts=True, source="custom")


def cron_start():
    return launch_run(target=200, analyze=True, drafts=True, source="cron")
