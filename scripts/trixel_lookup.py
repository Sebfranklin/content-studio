#!/usr/bin/env python3
"""trixel_lookup.py - TrixelTech service lookup + compact index + least-recent next.

Usage:
  trixel_lookup.py "landing page"
  trixel_lookup.py --id starter_store
  trixel_lookup.py --list      compact 1-line-per-service (id | name | Naira price)
  trixel_lookup.py --index     compact JSON service index
  trixel_lookup.py --next      pick least recently posted service in state/trixel/history.jsonl
Exit 0 ok, 2 no exact match (still includes compact services_index), 1 error.
"""
import argparse, json, os, re, sys
from datetime import datetime

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
CATALOG = os.path.join(ROOT, "tracks", "trixel_catalog.json")
HISTORY = os.path.join(ROOT, "state", "trixel", "history.jsonl")
STOP = {"a", "an", "the", "for", "of", "and", "or", "to", "in", "on", "is", "are", "do", "does", "what", "which", "any", "me", "you", "offer", "list", "all", "please", "can", "i", "get", "have"}


def tokens(s):
    return {w.strip(".,!?;:\"'()").lower() for w in s.split()} - STOP


def naira_text(v):
    if v is None:
        return "custom quote"
    if isinstance(v, (int, float)):
        return "₦" + f"{int(v):,}"
    if isinstance(v, dict):
        lo, hi = v.get("min"), v.get("max")
        if lo is not None and hi is not None:
            return f"₦{int(lo):,}–₦{int(hi):,}"
        if lo is not None:
            return "from ₦" + f"{int(lo):,}"
    return str(v)


def service_price_text(v):
    if v.get("price") is not None:
        s = "₦" + f"{int(v['price']):,}"
        if "from" in str(v.get("price_type", "")).lower():
            s = "from " + s
        if "range" in str(v.get("price_type", "")).lower():
            s += "+"
        return s
    if v.get("price_min") is not None:
        s = f"₦{int(v['price_min']):,}–₦{int(v['price_max']):,}" if v.get("price_max") else "from ₦" + f"{int(v['price_min']):,}"
        if "+" in str(v.get("price_type", "")):
            s += "+"
        return s
    return "custom quote"


def compact_item(k, v):
    return {"id": k, "name": v.get("name", k), "naira": service_price_text(v),
            "price_type": v.get("price_type", "")}


def compact_index(services):
    return [compact_item(k, v) for k, v in services.items()]


def list_lines(services):
    lines = []
    for k, v in services.items():
        lines.append(f"{k} | {v.get('name', k)} | {service_price_text(v)}")
    return lines


def last_posted(services):
    """Return {service_id: last_iso_date} from state/trixel/history.jsonl."""
    last = {k: "" for k in services}
    if not os.path.exists(HISTORY):
        return last
    rows = []
    for line in open(HISTORY, encoding="utf-8"):
        try:
            rows.append(json.loads(line))
        except Exception:
            pass
    for r in rows:
        blob = " ".join(str(r.get(x, "")) for x in ("topic", "angle", "hook", "reason", "service", "service_id", "pillar")).lower()
        date = str(r.get("date", ""))
        matched = []
        direct = r.get("service_id") or r.get("service")
        if direct and direct in services:
            matched.append(direct)
        for k, v in services.items():
            name = v.get("name", "").lower()
            if k.lower() in blob or (name and name in blob):
                matched.append(k)
        for k in set(matched):
            if date > last.get(k, ""):
                last[k] = date
    return last


def pick_next(services):
    last = last_posted(services)
    def key(k):
        return (last.get(k, ""), list(services.keys()).index(k))
    return sorted(services.keys(), key=key)[0], last


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("query", nargs="?")
    ap.add_argument("--id")
    ap.add_argument("--list", action="store_true")
    ap.add_argument("--index", action="store_true")
    ap.add_argument("--next", action="store_true")
    a = ap.parse_args()
    cat = json.load(open(CATALOG, encoding="utf-8"))
    services = cat["services"]
    index = compact_index(services)
    if a.list:
        print("\n".join(list_lines(services)))
        return 0
    if a.index:
        print(json.dumps(index, ensure_ascii=False))
        return 0
    if a.next:
        nid, last = pick_next(services)
        print(json.dumps({"ok": True, "id": nid, "service": services[nid],
                          "selection": "least_recently_posted", "last_posted": last.get(nid, "") or "never",
                          "not_offered": cat["not_offered"], "custom_quote_triggers": cat["custom_quote_triggers"]}, ensure_ascii=False, indent=2))
        return 0
    if a.id:
        if a.id not in services:
            print(json.dumps({"ok": False, "error": f"unknown id {a.id}", "services_index": index}, ensure_ascii=False))
            return 2
        print(json.dumps({"ok": True, "id": a.id, "service": services[a.id],
                          "not_offered": cat["not_offered"], "custom_quote_triggers": cat["custom_quote_triggers"]}, ensure_ascii=False, indent=2))
        return 0
    if not a.query or not a.query.strip():
        print(json.dumps({"ok": True, "message": "compact Trixel service index", "services_index": index}, ensure_ascii=False, indent=2))
        return 0
    q = tokens(a.query)
    qn = a.query.lower().strip()
    broad = bool(re.search(r"(what|which|list|all|services?|catalog|offer|pricing|price list|menu)", qn)) and len(q) <= 4
    scored = []
    for k, v in services.items():
        name = v["name"].lower()
        words = tokens(k.replace("_", " ") + " " + name + " " + " ".join(v.get("inclusions", [])))
        score = len(q & words) * 2
        if qn and (qn in name or qn in k.replace("_", " ")):
            score += 8
        if q and q <= set(k.replace("_", " ").split()):
            score += 6
        if score:
            scored.append((score, k))
    scored.sort(reverse=True)
    if broad and (not scored or scored[0][0] <= 4):
        print(json.dumps({"ok": True, "message": "compact Trixel service index", "services_index": index,
                          "not_offered": cat["not_offered"]}, ensure_ascii=False, indent=2))
        return 0
    if not scored:
        print(json.dumps({"ok": False, "query": a.query,
                          "message": "no exact service matched; use a service id/name from services_index",
                          "services_index": index,
                          "not_offered": cat["not_offered"], "custom_quote_triggers": cat["custom_quote_triggers"]}, ensure_ascii=False, indent=2))
        return 2
    best_score, best_id = scored[0]
    out = {"ok": True, "query": a.query, "id": best_id, "service": services[best_id],
           "not_offered": cat["not_offered"], "custom_quote_triggers": cat["custom_quote_triggers"]}
    if len(scored) > 1:
        out["also_considered"] = [k for s, k in scored[1:4]]
        out["also_considered_index"] = [compact_item(k, services[k]) for _, k in scored[1:4]]
    print(json.dumps(out, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
