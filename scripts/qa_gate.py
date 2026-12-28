#!/usr/bin/env python3
"""qa_gate.py - zero-token deterministic QA linter for content drafts.

Usage:
  qa_gate.py --draft 04_draft.json --facts 02_facts.json [--track personal|trixel] [--auto-rewrite | --no-llm]
Outputs JSON to stdout and writes 05_qa.json beside the draft. --auto-rewrite asks a
model to fix the failures; --no-llm refuses that call so a driving agent can answer
the failures itself (the two flags are mutually exclusive).
Exit 0 pass, 1 fail.
"""
import argparse, json, os, re, subprocess, sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
# Skill checkers live outside this repo, in the agent skills folders. Resolve them
# from HOME so the repo runs on any machine; override with CONTENT_SKILLS.
_SKILLS = os.environ.get("CONTENT_SKILLS") or os.path.expanduser("~/.agents/skills")
CHECK_X = os.path.join(_SKILLS, "x-post-writer", "scripts", "check_x.py")
CHECK_TT = os.path.join(_SKILLS, "tiktok-post-writer", "scripts", "check_tiktok.py")

BANLIST = [
    (r"here'?s\s+what\s+nobody\s+tells\s+you", "banned phrase: Here's what nobody tells you"),
    (r"\bunlock\w*", "banned phrase: Unlock"),
    (r"\bempower\w*", "banned phrase: Empower"),
    (r"\bseamless\w*", "banned phrase: Seamless"),
    (r"\belevate\w*", "banned phrase: Elevate"),
    (r"\bsupercharge\w*", "banned phrase: Supercharge"),
    (r"\brevolutioni[sz]e\w*", "banned phrase: Revolutionise"),
    (r"in\s+today'?s\s+fast[- ]paced\s+world", "banned phrase: In today's fast-paced world"),
    (r"whether\s+you'?re\s+[^.\n]{1,40}\s+or\s+[^.\n]{1,40}", "banned phrase: Whether you're X or Y"),
    (r"\bit'?s\s+not\s+[^.\n]{1,45}[,;—-]\s*it'?s\s+", "banned phrase: It's not X, it's Y"),
    (r"thread\s*🧵", "banned phrase: thread 🧵"),
    (r"\blike\s+if\s+you\s+agree\b|\bcomment\s+['\"]?yes\b|\btag\s+a\s+friend\b|\bfollow\s+for\s+more\b|\bretweet\s+if\b|\brt\s+if\b|\bdrop\s+a\s+like\b", "engagement bait"),
]
SECTION48 = [
    (r"\bbusiness\s+email\b", "Section 48: business email not offered"),
    (r"\bpen(?:etration)?[\s-]?test\w*", "Section 48: pentest not offered"),
    (r"\bcyber\s?security\s+audit\w*|\bsecurity\s+audit\w*", "Section 48: cybersecurity audit not offered"),
    (r"\bmalware\s+monitor\w*|\bsecurity\s+monitor\w*", "Section 48: security monitoring not offered"),
    (r"\bwhats\s?app\s+(ai|bot|bots|api)\b", "Section 48: WhatsApp AI/API not offered"),
    (r"\bguarantee\w*\s+(rank|first[- ]page|#1)\b|\b(first[- ]page|#1)\s+guarantee\w*", "Section 48: ranking guarantee not offered"),
    (r"\bunlimited\s+(hosting|storage|revisions?|maintenance|development|support)\b", "Section 48: unlimited promise not offered"),
]


def flatten_strings(obj, out=None):
    if out is None:
        out = []
    if isinstance(obj, str):
        out.append(obj)
    elif isinstance(obj, dict):
        for k, v in obj.items():
            if k in ("image_prompt",):
                continue
            flatten_strings(v, out)
    elif isinstance(obj, list):
        for v in obj:
            flatten_strings(v, out)
    return out


def units(d):
    if isinstance(d.get("tweets"), list):
        return [str(t) for t in d["tweets"]]
    if isinstance(d.get("slides"), list):
        return [str(s.get("headline", "")) + " " + str(s.get("subline", "")) for s in d["slides"] if isinstance(s, dict)]
    if d.get("format") == "short_video":
        return [str(d.get("script", "")), str(d.get("caption", ""))]
    return flatten_strings(d)


def collect_fact_items(facts):
    items = []

    def walk(o):
        if isinstance(o, dict):
            if o.get("url") and (o.get("date") or o.get("publishedDate")):
                items.append(o)
            for v in o.values():
                walk(v)
        elif isinstance(o, list):
            for v in o:
                walk(v)
    walk(facts)
    return items


def run_proc(cmd, stdin_text=None):
    try:
        p = subprocess.run(cmd, input=stdin_text, capture_output=True, text=True, timeout=60)
        return p.returncode, p.stdout, p.stderr
    except Exception as e:
        return 99, "", str(e)


def platform_checks(d, failures, warnings, checks):
    fmt = str(d.get("format", "")).lower()
    if "x" in fmt or fmt in ("thread", "x_thread"):
        tweets = d.get("tweets")
        if not isinstance(tweets, list) or not tweets:
            failures.append("X format draft has no tweets[]")
            return
        mode = "thread" if len(tweets) > 1 else "single"
        text = "\n\n---\n\n".join(str(t) for t in tweets)
        rc, out, err = run_proc([sys.executable, CHECK_X, "--stdin", "--mode", mode, "--json"], text)
        try:
            res = json.loads(out)
        except Exception:
            res = {"passed": False, "critical_failures": [f"check_x failed: {(err or out)[:150]}"]}
        checks["check_x"] = {"passed": res.get("passed"), "score": res.get("score"),
                             "weighted_chars": (res.get("metrics") or {}).get("weighted_chars")}
        for f in res.get("critical_failures") or []:
            failures.append("X: " + str(f))
        if not res.get("passed") and not (res.get("critical_failures") or []):
            failures.append("X: checker reported FAIL")
        for w in res.get("warnings") or []:
            warnings.append("X warn: " + str(w)[:120])
    if fmt == "short_video":
        caption = str(d.get("caption", ""))
        script = str(d.get("script", ""))
        os.makedirs(os.path.join(ROOT, "tmp"), exist_ok=True)
        sp = os.path.join(ROOT, "tmp", f"qa_script_{os.getpid()}.txt")
        with open(sp, "w", encoding="utf-8") as f:
            f.write(script)
        kws = d.get("search_keywords") or []
        cmd = [sys.executable, CHECK_TT, "--text", caption, "--script-file", sp, "--format", "video", "--json"]
        if kws:
            cmd += ["--keyword", str(kws[0])]
        rc, out, err = run_proc(cmd)
        try:
            os.unlink(sp)
        except OSError:
            pass
        try:
            res = json.loads(out)
        except Exception:
            res = {"passed": False, "critical_failures": [f"check_tiktok failed: {(err or out)[:150]}"]}
        checks["check_tiktok"] = {"passed": res.get("passed"), "score": res.get("score")}
        for f in res.get("critical_failures") or []:
            failures.append("TikTok: " + str(f))
        if not res.get("passed") and not (res.get("critical_failures") or []):
            failures.append("TikTok: checker reported FAIL")
        for w in res.get("warnings") or []:
            warnings.append("TikTok warn: " + str(w)[:120])


NEGATION_RE = [
    r"\bnot\s+offered\b", r"\bnot\s+included\b", r"\bdoesn'?t\s+include\b",
    r"\bdo\s+not\s+offer\b", r"\bdon'?t\s+offer\b", r"\bdon'?t\s+build\b",
    r"\boutside\b", r"\bexcluded\b", r"\bnever\s+promise\b", r"\bisn'?t\s+included\b",
]
NEG_WORD_RE = re.compile(r"[A-Za-z0-9']+")
WORD_WINDOW = 6


def _word_span(words, start, end):
    first = last = None
    for i, (ws, we) in enumerate(words):
        if we > start and ws < end:
            if first is None:
                first = i
            last = i
    return first, last


def _negated_matches(low, pat):
    """Return matches of pat in low, with True when a negation phrase is within 6 words."""
    norm = low.replace("\u2019", "'")
    words = [(m.start(), m.end()) for m in NEG_WORD_RE.finditer(norm)]
    neg_spans = []
    for np in NEGATION_RE:
        for nm in re.finditer(np, norm, re.I):
            nf, nl = _word_span(words, nm.start(), nm.end())
            if nf is not None:
                neg_spans.append((nf, nl))
    out = []
    for m in re.finditer(pat, norm, re.I):
        f, l = _word_span(words, m.start(), m.end())
        if f is None:
            out.append((m, False))
            continue
        neg = False
        for nf, nl in neg_spans:
            if nl < f:
                between = f - nl - 1
            elif l < nf:
                between = nf - l - 1
            else:
                between = 0
            if between <= WORD_WINDOW:
                # also require close-enough sentence proximity (same paragraph)
                gap = norm[words[nl][1]:words[f][0]] if nl < f else norm[words[l][1]:words[nf][0]]
                if "\n\n" not in gap and len(gap) < 240:
                    neg = True
                    break
        out.append((m, neg))
    return out


def draft_signature(path_or_obj):
    """Stable sha256 over the draft JSON (file path or already-loaded object)."""
    import hashlib
    if isinstance(path_or_obj, str):
        obj = json.load(open(path_or_obj, encoding="utf-8"))
    else:
        obj = path_or_obj
    blob = json.dumps(obj, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(blob.encode("utf-8")).hexdigest()


def write_json(p, d):
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "w", encoding="utf-8") as f:
        json.dump(d, f, ensure_ascii=False, indent=2)


def ensure_current_qa(rdir):
    """Verify/refresh runs/<id>/05_qa.json against the current 04_draft.json.

    Refreshes a legacy passed record that has no draft_hash when the current
    draft evaluates clean; refuses when the current draft fails or when a
    hashed QA record does not match the current draft (stale).
    Writes 05_qa.json = {passed, failures, warnings, checks, draft_hash}.
    Returns (passed_bool, qa_dict).
    """
    draft_path = os.path.join(rdir, "04_draft.json")
    facts_path = os.path.join(rdir, "02_facts.json")
    qa_path = os.path.join(rdir, "05_qa.json")
    try:
        wrapper = json.load(open(draft_path, encoding="utf-8"))
    except Exception as e:
        qa = {"passed": False, "failures": ["draft unreadable: " + str(e)[:160]],
              "warnings": [], "checks": {}, "draft_hash": ""}
        return False, qa
    draft = wrapper.get("draft", wrapper) if isinstance(wrapper, dict) else {}
    facts = {}
    if os.path.exists(facts_path):
        try:
            facts = json.load(open(facts_path, encoding="utf-8"))
        except Exception:
            facts = {}
    track = "personal"
    brief_path = os.path.join(rdir, "brief.json")
    if os.path.exists(brief_path):
        try:
            track = (json.load(open(brief_path, encoding="utf-8")) or {}).get("track") \
                or draft.get("track", "personal")
        except Exception:
            pass
    else:
        track = draft.get("track", "personal")
    sig = draft_signature(draft_path)
    existing = {}
    if os.path.exists(qa_path):
        try:
            existing = json.load(open(qa_path, encoding="utf-8")) or {}
        except Exception:
            existing = {}
    has_existing = bool(existing)
    legacy_pass = has_existing and bool(existing.get("passed")) and not existing.get("draft_hash")
    hash_match = has_existing and existing.get("draft_hash") == sig
    stale = has_existing and not legacy_pass and not hash_match
    res = evaluate(draft, facts, track)
    failures = list(res["failures"])
    warnings = list(res["warnings"])
    passed = bool(res["passed"]) and not stale and (not has_existing or legacy_pass or hash_match)
    if stale:
        failures.append("QA is stale for the current 04_draft.json; run studio.py draft again first")
    elif has_existing and not passed and not res["failures"]:
        failures.append("QA has not passed; run studio.py draft again first")
    qa = {"passed": passed, "failures": failures, "warnings": warnings,
          "checks": res["checks"],
          "draft_hash": (existing.get("draft_hash") or "") if stale else sig}
    try:
        write_json(qa_path, qa)
    except Exception:
        pass
    return passed, qa


def _copy_quality(text):
    t = str(text or "").strip()
    if not t:
        return True, ""
    words = re.findall(r"[A-Za-z0-9']+", t)
    sents = [x for x in re.split(r"[.!?]+", t) if x.strip()]
    if not sents:
        return False, "no complete sentence"
    lens = [len(re.findall(r"[A-Za-z0-9']+", x)) for x in sents]
    avg = sum(lens) / float(len(lens))
    if len(words) < 6:
        return False, f"clipped fragment ({len(words)} words)"
    if avg < 6:
        return False, f"clipped choppy copy ({avg:.1f} words per sentence)"
    return True, ""


# --- striking-data + source-in-story (Franklin, 2026-12-28) -----------------------
# A fact sitting in 02_facts.json proves nothing about the draft. The old grounding check
# only asked whether some verified fact EXISTED; a draft could invent a number, or bury a
# real one in a footnote, and still pass. These four checks close that hole deterministically:
#   1. every number in the draft must appear in a fact's value/claim/snippet (no invented stats)
#   2. every fact carrying a number needs a quoted snippet read off the page (no paraphrase-only)
#   3. a numeric claim must be spoken WITH its source named nearby (not only in a footer)
#   4. at least one striking figure must be present (a large magnitude, not a tame %), unless
#      the draft carries no numbers at all, in which case a warning says so out loud.
_NUM_RE = re.compile(r"\d+(?:\.\d+)?(?:,\d{3})*(?:\.\d+)?")
_STRIKING = [
    (re.compile(r"\b\d[\d,.]*\s*(?:million|billion|trillion)\b", re.I), "million/billion-scale"),
    (re.compile(r"\b\d[\d,.]*\s*(?:per|a|every)\s+(?:second|minute|hour|day)\b", re.I), "per-time rate"),
    (re.compile(r"\b\d{1,3}(?:\.\d+)?\s*(?:%|percent)\b", re.I), "percentage"),
    (re.compile(r"\b(?:one|two|three|four|five|six|seven|eight|nine|ten|half|quarter|third)[- ](?:in|every|of)\b", re.I), "one-in-N framing"),
]
_SOURCE_WORDS = ("according to", "world health organization", "world food programme",
                 "united nations", "who counts", "who says", "wfp", "world food program",
                 "unicef", "un", "unesco", "world bank", "imf", "reuters", "associated press", "ap",
                 "the bureau", "statista", "galup", "gallup", "pew", "national bureau", "cdc", "nih",
                 "johns hopkins", "oxford", "cambridge", "harvard", "stanford", "mit",
                 "genesis", "nehemiah", "mark", "psalm", "john", "matthew", "luke", "acts", "romans",
                 "corinthians", "proverbs", "isaiah", "jeremiah", "daniel", "exodus", "deuteronomy")


_MAG_RE = re.compile(r"\d+(?:\.\d+)?\s*(million|billion|trillion)", re.I)


def _head_numbers(items):
    """(number, magnitude) pairs a draft may use: the FIRST number that carries a
    magnitude word in the fact's `value`, falling back to the first number in `claim`.

    A fact whose value is "266 million people in 47 countries" licenses 266, not 47:
    mining every number in a fact let a draft borrow 47 and call it "47 million deaths".
    Snippets are never mined for the same reason."""
    pairs = []
    for f in items:
        val = str(f.get("value", ""))
        m = _MAG_RE.search(val)
        if m:
            num = _NUM_RE.search(m.group(0)).group(0).replace(",", "")
            pairs.append((num, m.group(1).lower()))
            continue
        m2 = _MAG_RE.search(str(f.get("claim", "")))
        if m2:
            num = _NUM_RE.search(m2.group(0)).group(0).replace(",", "")
            pairs.append((num, m2.group(1).lower()))
    return pairs


def _fact_numbers(items):
    """All numbers in value/claim — used only to report pool size, never to license."""
    nums = set()
    for f in items:
        for field in ("value", "claim"):
            for m in _NUM_RE.finditer(str(f.get(field, ""))):
                nums.add(m.group(0).replace(",", ""))
    return nums


def _draft_numbers(text):
    return [m.group(0).replace(",", "") for m in _NUM_RE.finditer(text)]


def _number_matches(n, pool):
    if n in pool:
        return True
    try:
        v = float(n)
    except ValueError:
        return False
    for p in pool:
        try:
            if abs(float(p) - v) < 1e-9:
                return True
        except ValueError:
            continue
    return False


def _norm_text(t):
    return re.sub(r"[^a-z0-9 ]+", " ", (t or "").lower())


def striking_data_checks(draft, fact_items, failures, warnings, checks):
    text = " ".join(units(draft))
    low = _norm_text(text)
    # 2. quoted snippet required for any fact carrying a number
    for f in fact_items:
        blob = " ".join(str(f.get(k, "")) for k in ("value", "claim"))
        if _NUM_RE.search(blob):
            snip = str(f.get("quoted_snippet") or f.get("quote") or f.get("snippet") or "").strip()
            if len(snip) < 20:
                failures.append(f"fact without quoted snippet (paraphrase only): {(f.get('claim') or f.get('value') or '')[:80]}")
            if not str(f.get("source_name") or f.get("source") or "").strip():
                failures.append(f"fact has no source name to speak: {(f.get('claim') or f.get('value') or '')[:80]}")
    # 1. no invented numbers, and no borrowed ones: a magnitude claim ("47 million") must
    # match a fact's headline (number, magnitude) pair. A bare number with no magnitude is
    # checked against every number in value/claim, which is safe: it carries no claim of scale.
    pool = _fact_numbers(fact_items)
    heads = _head_numbers(fact_items)
    head_nums = {n for n, _ in heads}
    mag_claims = [(_NUM_RE.search(m.group(0)).group(0).replace(",", ""), m.group(1).lower())
                  for m in _MAG_RE.finditer(text)]
    borrowed = sorted({f"{n} {mag}" for n, mag in mag_claims if (n, mag) not in heads})
    if borrowed:
        failures.append("magnitude claim(s) with no matching fact (borrowed or invented): " + ", ".join(borrowed[:6]))
    invented = sorted({n for n in _draft_numbers(text)
                       if not _number_matches(n, pool) and not _number_matches(n, head_nums)})
    if invented:
        failures.append("number(s) not in 02_facts.json: " + ", ".join(invented[:6]))
    checks["fact_headlines"] = [f"{n} {m}" for n, m in heads]
    checks["numbers_in_draft"] = len(_draft_numbers(text))
    checks["numbers_in_facts"] = len(pool)
    # 3. a numeric claim is spoken with its source nearby: in the same sentence, or named
    # in the previous one ("The WHO counts ten million. It counts 4.9 million..."). Forcing
    # the full name into every sentence would teach stilted repetition, so attribution that
    # immediately precedes the number counts as spoken.
    if _draft_numbers(text):
        sents = re.split(r"(?<=[.!?])\s+", text)
        def _has_source(s):
            w = _norm_text(s)
            return any(re.search(r"\b" + re.escape(x) + r"\b", w) for x in _SOURCE_WORDS)
        unspoken = 0
        for i, s in enumerate(sents):
            if _NUM_RE.search(s):
                prev = sents[i-1] if i > 0 else ""
                if not (_has_source(s) or _has_source(prev)):
                    unspoken += 1
        checks["numeric_sentences_without_source"] = unspoken
        if unspoken:
            failures.append(f"{unspoken} numeric sentence(s) spoken without naming the source")
    else:
        warnings.append("no numbers in draft: striking-data check cannot pass on assertion, add a verified figure or accept the gap")
    # 4. at least one striking figure
    kinds = [label for pat, label in _STRIKING if pat.search(text)]
    checks["striking_kinds"] = kinds
    if _draft_numbers(text) and not kinds:
        failures.append("no striking figure (million-scale, per-time rate, %, or one-in-N): numbers present but tame")


def evaluate(draft, facts, track):
    failures, warnings, checks = [], [], {}
    all_text = "\n".join(flatten_strings(draft))
    low = all_text.lower()
    # 1. banlist + em-dash
    for pat, label in BANLIST:
        if re.search(pat, low, re.I):
            failures.append(label)
    for u in units(draft):
        if u.count("—") > 1:
            failures.append("em-dash overuse: " + u.count("—").__str__() + " em-dashes in one unit")
            break
    # 2. Trixel Section 48
    if (track or draft.get("track")) == "trixel":
        for pat, label in SECTION48:
            matches = _negated_matches(low, pat)
            if any(not neg for _, neg in matches):
                failures.append(label)
    # 3. grounding
    fact_items = collect_fact_items(facts)
    valid_facts = [f for f in fact_items if str(f.get("url", "")).startswith("http") and f.get("date")]
    has_stat = bool(re.search(r"\d+(?:\.\d+)?\s*%|\b\d[\d,.]*\s*percent\b", all_text, re.I))
    has_quote = bool(re.search(r"[\"“][^\"”]{8,}[\"”]|according to\s+[A-Z]", all_text))
    # A verbatim Bible verse is a source we can name, not an ungrounded quote.
    # Mark it in the draft (source: "scripture") or use a book-chapter-verse pattern
    # so the rewriter never paraphrases scripture.
    scripture = bool(re.search(r"\b(?:Genesis|Exodus|Leviticus|Numbers|Deuteronomy|Joshua|Judges|Ruth|1\s?Samuel|2\s?Samuel|1\s?Kings|2\s?Kings|1\s?Chronicles|2\s?Chronicles|Ezra|Nehemiah|Esther|Job|Psalms?|Proverbs|Ecclesiastes|Song of (?:Solomon|Songs)|Isaiah|Jeremiah|Lamentations|Ezekiel|Daniel|Hosea|Joel|Amos|Obadiah|Jonah|Micah|Nahum|Habakkuk|Zephaniah|Haggai|Zechariah|Malachi|Matthew|Mark|Luke|John|Acts|Romans|1\s?Corinthians|2\s?Corinthians|Galatians|Ephesians|Philippians|Colossians|1\s?Thessalonians|2\s?Thessalonians|1\s?Timothy|2\s?Timothy|Titus|Philemon|Hebrews|James|1\s?Peter|2\s?Peter|1\s?John|2\s?John|3\s?John|Jude|Revelation)\s+\d{1,3}:\d{1,3}\b", all_text, re.I))
    if (has_stat and not valid_facts) or (has_quote and not valid_facts and not scripture):
        failures.append("ungrounded stat/quote: no verified url+date fact in 02_facts.json")
    checks["scripture"] = scripture
    checks["facts_available"] = len(valid_facts)
    # 3b. striking data + source-in-story: grounding that can be read, not just stored
    striking_data_checks(draft, fact_items, failures, warnings, checks)
    # 4. typography + text hygiene (upgrade 4)
    slides = draft.get("slides") or []
    for i, sl in enumerate(slides):
        if not isinstance(sl, dict):
            continue
        kick = (sl.get("kicker") or sl.get("pill") or "").strip().lower()
        head = (sl.get("headline") or "").strip().lower()
        body = (sl.get("body") or sl.get("subline") or "").strip().lower()
        if kick and (kick == head or kick == body):
            failures.append(f"slide {i+1}: kicker repeats the headline/body")
        for field in ("headline", "body", "subline"):
            txt = (sl.get(field) or "").strip()
            words = txt.split()
            if len(words) >= 8 and len(words[-1]) <= 2 and words[-1].lower() in ("a", "an", "the", "of", "to", "in", "on", "and", "or", "is"):
                warnings.append(f"slide {i+1}: orphan last word in {field}: {words[-1]!r}")
    tweets = draft.get("tweets") or []
    for i, tw in enumerate(tweets):
        t = tw if isinstance(tw, str) else str(tw)
        if len(t) > 280:
            failures.append(f"tweet {i+1}: {len(t)} chars, over 280")
    # 4b. platform verifier
    # 4c. copy continuity + detailed image prompts
    for i, sl in enumerate(slides):
        if not isinstance(sl, dict):
            continue
        for field in ("subline", "body"):
            ok, why = _copy_quality(sl.get(field))
            if not ok:
                failures.append(f"slide {i+1} {field}: {why}")
        if str(draft.get("format", "")).lower() == "carousel":
            ip = str(sl.get("image_prompt") or "").strip()
            if len(ip.split()) < 10:
                failures.append(f"slide {i+1}: image_prompt missing or too thin (need a detailed visual prompt)")
    for i, tw in enumerate(tweets):
        ok, why = _copy_quality(tw)
        if not ok:
            failures.append(f"tweet {i+1}: {why}")
    platform_checks(draft, failures, warnings, checks)
    # dedupe preserving order
    seen = set()
    failures = [f for f in failures if not (f in seen or seen.add(f))]
    return {"passed": not failures, "failures": failures, "warnings": warnings, "checks": checks}


def auto_rewrite(path, wrapper, draft, facts, result, track, run_id):
    import writer
    facts_list = writer.collect_facts(facts)
    tail = {
        "task": "qa_rewrite",
        "track": track or draft.get("track", "personal"),
        "failed_draft": draft,
        "fail_reasons": result["failures"],
        "warnings": result["warnings"],
        "facts": facts_list,
        "schema": "Return corrected JSON with the exact same format/schema as failed_draft.",
    }
    # Per-run model (brief.model) must win here too, not just draft/design.
    _brief_path = os.path.join(os.path.dirname(os.path.abspath(path)), "brief.json")
    _model = None
    try:
        _b = json.load(open(_brief_path, encoding="utf-8"))
        _model = _b.get("model") or None
    except Exception:
        pass
    content, usage = writer.call_sail(writer.REWRITE_SYSTEM, json.dumps(tail, ensure_ascii=False),
                                      tier="balanced", mode="qa_rewrite", run_id=run_id, model=_model)
    new_draft = writer.parse_json_text(content)
    # preserve wrapper metadata if the original had one
    if wrapper and "draft" in wrapper:
        wrapper["draft"] = new_draft
        for _k in ("track", "hook", "hook_index", "visual_mode", "format"):
            if _k in draft and _k not in new_draft:
                new_draft[_k] = draft[_k]
        new_draft.setdefault("track", track or draft.get("track", "personal"))
        writer.write_json(path, wrapper)
    else:
        writer.write_json(path, new_draft)
    res2 = evaluate(new_draft, facts, track)
    res2["rewritten"] = True
    res2["rewrite_usage"] = usage
    if not res2["passed"]:
        res2["warnings"].append("WARN: still failing after one rewrite: " + "; ".join(res2["failures"])[:180])
    return res2


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--draft", required=True)
    ap.add_argument("--facts", default="")
    ap.add_argument("--track", default="")
    mode = ap.add_mutually_exclusive_group()
    mode.add_argument("--auto-rewrite", action="store_true")
    mode.add_argument("--no-llm", action="store_true",
                      help="never call a model: report the failures instead of rewriting")
    a = ap.parse_args()
    wrapper = json.load(open(a.draft, encoding="utf-8"))
    draft = wrapper.get("draft", wrapper) if isinstance(wrapper, dict) else {}
    facts = {}
    if a.facts and os.path.exists(a.facts):
        facts = json.load(open(a.facts, encoding="utf-8"))
    track = a.track or draft.get("track", "personal")
    res = evaluate(draft, facts, track)
    run_id = ""
    rdir = os.path.dirname(os.path.abspath(a.draft))
    _base = os.path.basename(rdir)
    _runs_root = os.path.abspath(os.path.join(os.path.dirname(HERE), "runs"))
    if _base and (re.match(r"^\d{8}-", _base)
                  or os.path.abspath(os.path.dirname(rdir)) == _runs_root):
        run_id = _base
    if not res["passed"] and a.no_llm:
        # A driving agent answers the failures itself; no provider is touched.
        res["no_llm"] = True
        res["warnings"].append("no-llm: rewrite skipped, fix the failures and submit the draft again")
    elif not res["passed"] and a.auto_rewrite:
        try:
            res = auto_rewrite(a.draft, wrapper, draft, facts, res, track, run_id)
        except Exception as e:
            res["warnings"].append("WARN: auto-rewrite failed: " + str(e)[:150])
    # save QA record beside draft; include the draft signature so render can
    # refuse a stale QA record after 04_draft.json changes.
    try:
        res["draft_hash"] = draft_signature(a.draft)
    except Exception:
        res["draft_hash"] = ""
    try:
        import writer as _w
        _w.write_json(os.path.join(os.path.dirname(a.draft), "05_qa.json"), res)
    except Exception:
        pass
    print(json.dumps(res, ensure_ascii=False, indent=2))
    return 0 if res["passed"] else 1


if __name__ == "__main__":
    sys.exit(main())
