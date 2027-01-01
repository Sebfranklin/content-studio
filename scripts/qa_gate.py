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


# ---------------------------------------------- spoken body, lineage and numbers
# One definition of "the words that were voiced", shared by qa_gate, studio and
# render_video. Before this, QA hashed 04_draft.json while the voice spoke an edited
# 04_script.md, and nothing compared the burned captions with the script (e541 §D4-D5).

SCRIPT = "04_script.md"
TTS = "07_tts.txt"
VOICE = "audio/vo-final.mp3"
STT = "audio/stt-words.json"
QA = "05_qa.json"
_SCRIPT_META = re.compile(r"^(?:run|hook|chosen angle|track|slot|format|voice|model)\s*:", re.I)


_SPOKEN_HEADING = re.compile(r"\b(spoken|script|voice\s?over|vo)\b", re.I)


def spoken_text(markdown):
    """The spoken body of a script/markdown file: the section that is read aloud.

    Headings, metadata lines and comments are dropped; so are sections that are not
    voiced at all (sources, caveats), because a URL's digits are not spoken words.
    Falls back to the whole document when no section header names a spoken script.
    Whitespace-normalised, so a reflow never looks like a content change."""
    lines = str(markdown or "").splitlines()
    has_spoken_section = any(ln.lstrip().startswith("#") and _SPOKEN_HEADING.search(ln)
                             for ln in lines)
    in_spoken, kept = not has_spoken_section, []
    for line in lines:
        s = line.strip()
        if s.startswith("#"):
            in_spoken = bool(_SPOKEN_HEADING.search(s))
            continue
        if not in_spoken or not s or s.startswith("<!--") or s.startswith(">"):
            continue
        if _SCRIPT_META.match(s):
            continue
        kept.append(s)
    return " ".join(" ".join(kept).split())


def body_hash(text):
    """Stable sha256 over the normalised spoken body."""
    import hashlib
    return hashlib.sha256(" ".join(str(text or "").split()).encode("utf-8")).hexdigest()


def spoken_body(draft):
    """The voice's words, straight from the draft object (short_video: `script`)."""
    if not isinstance(draft, dict):
        return ""
    if draft.get("script"):
        return spoken_text(draft["script"])
    return " ".join(" ".join(units(draft)).split())


def script_body(rdir):
    p = os.path.join(rdir, SCRIPT)
    if not os.path.isfile(p):
        return ""
    return spoken_text(open(p, encoding="utf-8").read())


def tts_body(rdir):
    p = os.path.join(rdir, TTS)
    if not os.path.isfile(p):
        return ""
    return spoken_text(open(p, encoding="utf-8").read())


def file_hash(path):
    import hashlib
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def write_spoken_files(rdir):
    """Write 04_script.md and 07_tts.txt from ONE approved spoken body.

    The script is a derivative of the approved draft, not a hand-edited second source
    (§R2). If the draft is gone, the tts file is rebuilt from the script that exists."""
    draft_path = os.path.join(rdir, "04_draft.json")
    if os.path.isfile(draft_path):
        try:
            wrapper = json.load(open(draft_path, encoding="utf-8"))
        except Exception as e:
            return {"ok": False, "error": "04_draft.json unreadable: " + str(e)[:120]}
        draft = wrapper.get("draft", wrapper) if isinstance(wrapper, dict) else {}
        body = spoken_body(draft)
        origin = "04_draft.json"
    else:
        body = script_body(rdir)
        origin = SCRIPT
    if not body:
        return {"ok": False, "error": "no spoken body to write: no 04_draft.json and no 04_script.md"}
    if origin == "04_draft.json":
        header = ("# 04_script.md\n\nRun: `%s`\n\n"
                  "<!-- written by qa_gate.write_spoken_files from 04_draft.json; "
                  "edit the draft, not this file -->\n\n## Spoken script (display spelling)\n\n"
                  % os.path.basename(os.path.realpath(rdir)))
        with open(os.path.join(rdir, SCRIPT), "w", encoding="utf-8") as f:
            f.write(header + body + "\n")
    with open(os.path.join(rdir, TTS), "w", encoding="utf-8") as f:
        f.write(body + "\n")
    return {"ok": True, "origin": origin, "script": body_hash(body),
            "tts": body_hash(tts_body(rdir)), "words": len(body.split())}


def lineage(rdir):
    """Every hash a downstream approval depends on, read off the files themselves."""
    from datetime import datetime, timezone
    out = {"at": datetime.now(timezone.utc).isoformat(timespec="seconds")}
    out["script"] = body_hash(script_body(rdir)) if os.path.isfile(
        os.path.join(rdir, SCRIPT)) else ""
    out["tts"] = body_hash(tts_body(rdir)) if os.path.isfile(
        os.path.join(rdir, TTS)) else ""
    out["draft"] = draft_signature(os.path.join(rdir, "04_draft.json")) if os.path.isfile(
        os.path.join(rdir, "04_draft.json")) else ""
    p = os.path.join(rdir, VOICE)
    out["voice"] = file_hash(p) if os.path.isfile(p) else ""
    # The transcript is hashed by its words, not its bytes: the canonical normaliser
    # rewrites the file's formatting and that is not a change of what was said.
    out["stt"] = body_hash(_words_text(rdir))
    return out


def _words_text(rdir):
    doc = json.load(open(os.path.join(rdir, STT), encoding="utf-8")) if os.path.isfile(
        os.path.join(rdir, STT)) else None
    if doc is None:
        return ""
    rows = doc.get("words") if isinstance(doc, dict) else doc
    if not isinstance(rows, list):
        return ""
    return " ".join(str(r.get("text") or r.get("word") or "") for r in rows if isinstance(r, dict))


def draft_script_problems(rdir):
    """QA must evaluate the body that ships: 04_script.md == the draft's spoken body.

    On e541 QA hashed 04_draft.json while a hand-edited 04_script.md was voiced (§D4),
    so the only automated quality gate reviewed words nobody heard."""
    draft_path = os.path.join(rdir, "04_draft.json")
    if not os.path.isfile(draft_path) or not os.path.isfile(os.path.join(rdir, SCRIPT)):
        return []
    try:
        wrapper = json.load(open(draft_path, encoding="utf-8"))
    except Exception:
        return []
    draft = wrapper.get("draft", wrapper) if isinstance(wrapper, dict) else {}
    approved = spoken_body(draft)
    written = script_body(rdir)
    if approved and written and body_hash(approved) != body_hash(written):
        return ["04_script.md is not the approved spoken body: it differs from 04_draft.json, "
                "so QA evaluated words that were never voiced"]
    return []


def record_lineage(rdir):
    """Persist the current script/TTS/voice/STT hashes into 05_qa.json.

    Called when the script is approved. Editing the script afterwards leaves this
    record stale on purpose: the approval was for those words."""
    cur = lineage(rdir)
    if not (cur["script"] or cur["tts"] or cur["draft"]):
        return {"ok": False, "error": "nothing to record: no 04_script.md, 07_tts.txt or 04_draft.json"}
    qa_path = os.path.join(rdir, QA)
    qa = {}
    if os.path.isfile(qa_path):
        try:
            qa = json.load(open(qa_path, encoding="utf-8")) or {}
        except Exception:
            qa = {}
    qa["lineage"] = cur
    write_json(qa_path, qa)
    return {"ok": True, "lineage": cur}


LINEAGE_FIELDS = (("script", SCRIPT), ("tts", TTS), ("voice", VOICE), ("stt", STT))


def lineage_problems(rdir):
    """(problems, notes): does the approved lineage describe these files, all of them?

    Every field is required on both sides. A missing TTS file, an empty voice hash or a
    QA record that never passed is a missing approval, not an absent comparison (§D4)."""
    problems, notes = [], {}
    cur = lineage(rdir)
    notes["script_sha256"] = cur["script"]
    notes["tts_sha256"] = cur["tts"]
    qa_path = os.path.join(rdir, QA)
    qa = None
    if os.path.isfile(qa_path):
        try:
            qa = json.load(open(qa_path, encoding="utf-8"))
        except Exception:
            qa = None
        if not isinstance(qa, dict) or not qa:
            problems.append("05_qa.json is empty or unreadable: that is not an approval")
            qa = {}
    else:
        problems.append("no 05_qa.json: the spoken script has no recorded approval (lineage missing)")
    if isinstance(qa, dict) and qa.get("passed") is not True:
        problems.append("05_qa.json has not passed: no approved spoken body to track")
    problems.extend(draft_script_problems(rdir))
    rec = qa.get("lineage") if isinstance(qa, dict) and isinstance(
        qa.get("lineage"), dict) else {}
    if not rec:
        problems.append("05_qa.json holds no script/TTS/voice/STT lineage record")
    for key, label in LINEAGE_FIELDS:
        if not cur.get(key):
            problems.append("%s is missing or empty: the lineage cannot be established" % label)
        elif rec and not rec.get(key):
            problems.append("05_qa.json records no %s hash (approval predates the file)" % label)
        elif rec and rec[key] != cur[key]:
            problems.append("%s changed since QA: the approval was for the hashed body" % label)
    return problems, notes


# --- numbers: the script, the transcript, and the one-way comparison ------------
_UNITS = {"zero": 0, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6,
          "seven": 7, "eight": 8, "nine": 9, "ten": 10, "eleven": 11, "twelve": 12,
          "thirteen": 13, "fourteen": 14, "fifteen": 15, "sixteen": 16, "seventeen": 17,
          "eighteen": 18, "nineteen": 19}
_TENS = {"twenty": 20, "thirty": 30, "forty": 40, "fifty": 50, "sixty": 60,
         "seventy": 70, "eighty": 80, "ninety": 90}
_SCALES = {"hundred": 100, "thousand": 1000, "million": 1000000, "billion": 1000000000}
# Ordinals combine with a tens word ('twenty first' is 21) and with a decimal run
# ('one point eight' is 1.8). Both are read aloud exactly like their digit form, so the
# transcript's '21st' / '1.8' and the script's words are the same number (2026-12-31:
# a word-numbered script failed the positional check against its own transcript).
_ORDINALS = {"first": 1, "second": 2, "third": 3, "fourth": 4, "fifth": 5,
             "sixth": 6, "seventh": 7, "eighth": 8, "ninth": 9}


def _word_number(tokens):
    """'twenty seventy five' is not English; 'two thousand and seventy five' is 2075."""
    total, current = 0, 0
    seen = False
    for t in tokens:
        if t == "and":
            continue
        if t in _UNITS:
            current += _UNITS[t]
            seen = True
        elif t in _TENS:
            current += _TENS[t]
            seen = True
        elif t in _SCALES:
            scale = _SCALES[t]
            if scale >= 1000:
                total += (current or 1) * scale
                current = 0
            else:
                current = (current or 1) * scale
            seen = True
        else:
            return None
    return (total + current) if seen else None


def number_tokens(text):
    """Every number a reader hears, as canonical digit strings, IN ORDER.

    '2,075' -> '2075'; 'two thousand and seventy five' -> '2075'. Digits and number
    words are read in one pass so the returned list follows the sentence, which is what
    lets the gate compare occurrences rather than a set."""
    text = str(text or "")
    out = []
    toks = [(m.start(), m.end(), m.group(0)) for m in re.finditer(r"\d[\d,.]*|[A-Za-z]+", text)]
    i = 0
    while i < len(toks):
        start, end, tok = toks[i]
        if tok[0].isdigit():
            digits = tok.replace(",", "").rstrip(".")
            tail = text[end:end + 20].lstrip().lower()
            mult = 1
            for word, factor in (("million", 10 ** 6), ("billion", 10 ** 9), ("thousand", 1000)):
                if tail.startswith(word):
                    mult = factor
                    break
            try:
                val = float(digits) * mult
                out.append(str(int(val)) if val == int(val) else ("%g" % val))
            except ValueError:
                pass
            i += 1
            continue
        word = tok.lower()
        if word in _UNITS or word in _TENS or word in _SCALES:
            run = [word]
            j = i + 1
            while j < len(toks) and (toks[j][2].lower() in _UNITS or toks[j][2].lower() in _TENS
                                     or toks[j][2].lower() in _SCALES
                                     or toks[j][2].lower() == "and"):
                gap = text[toks[j - 1][1]:toks[j][0]]
                if not re.fullmatch(r"[\s-]*(?:and[\s-]+)?", gap, re.I):
                    break
                run.append(toks[j][2].lower())
                j += 1
            # decimal: 'one point eight' -> 1.8, 'two point nine' -> 2.9
            decimal = None
            if j + 1 < len(toks) and toks[j][2].lower() == "point" \
                    and re.fullmatch(r"[\s-]*", text[toks[j - 1][1]:toks[j][0]] or " "):
                k = j + 1
                frac = []
                while k < len(toks) and toks[k][2].lower() in _UNITS \
                        and re.fullmatch(r"[\s-]*", text[toks[k - 1][1]:toks[k][0]] or " "):
                    frac.append(_UNITS[toks[k][2].lower()])
                    k += 1
                if frac:
                    decimal = (k, ".".join([str(_word_number(run))]
                                            + [str(d) for d in frac]))
            if decimal is not None:
                i, digits = decimal
                out.append(digits)
                continue
            val = _word_number(run)
            # ordinal compound: 'twenty first' -> 21
            if (val is not None and len(run) == 1 and run[0] in _TENS and j < len(toks)
                    and toks[j][2].lower() in _ORDINALS
                    and re.fullmatch(r"[\s-]*", text[toks[j - 1][1]:toks[j][0]] or " ")):
                val += _ORDINALS[toks[j][2].lower()]
                j += 1
            if val is not None:
                out.append(str(val))
                i = j
                continue
        i += 1
    return out


def numeric_gate(script_text, words):
    """(problems, notes): every number in the script must be a number in the transcript.

    A comma is formatting ('2,075' vs '2075'). 275 is not 2075, and no tolerance makes
    it so. Numbers found only in the transcript are not proof of anything on their own
    and are recorded for review instead of failing the run."""
    wtext = " ".join(str(w.get("text", "")) for w in (words or []))
    a, b = number_tokens(script_text), number_tokens(wtext)
    problems, notes = [], {}
    notes["script_numbers"] = len(a)
    notes["stt_numbers"] = len(b)
    if a == b:
        return problems, notes
    # A set comparison passed a changed occurrence whenever the right value appeared
    # elsewhere (§D5). Compare position by position and name the first difference.
    first = next((i for i, (x, y) in enumerate(zip(a, b)) if x != y), min(len(a), len(b)))
    got = b[first] if first < len(b) else "nothing"
    want = a[first] if first < len(a) else "nothing"
    problems.append("number %d in the spoken script is %s but the STT word list has %s "
                    "(script %s; stt %s)" % (first + 1, want, got,
                                             ", ".join(a[:8]) or "none",
                                             ", ".join(b[:8]) or "none"))
    if len(a) != len(b):
        problems.append("number count differs: script %d, stt %d" % (len(a), len(b)))
    return problems, notes


def token_diffs(script_text, words, limit=6):
    """Non-numeric word differences, reported for a human, never auto-failed."""
    import difflib
    a = re.findall(r"[a-z0-9']+", str(script_text).lower())
    b = [re.findall(r"[a-z0-9']+", str(w.get("text", "")).lower()) for w in (words or [])]
    b = [x[0] for x in b if x]
    sm = difflib.SequenceMatcher(a=a, b=b, autojunk=False)
    out = []
    for tag, i1, i2, j1, j2 in sm.get_opcodes():
        if tag == "equal":
            continue
        out.append("%s: script %r -> stt %r" % (tag, " ".join(a[i1:i2]), " ".join(b[j1:j2])))
        if len(out) >= limit:
            break
    if out:
        out.insert(0, "Word token differences (for review, not auto-failed): %d" % len(out))
    return out


# ------------------------------------------------------- critic records (task 6)
# 05_critic.md on e541 was 744 bytes, ended mid-sentence, carried four scores and no
# verdict, and the script exited 0. A truncated critique cannot close a draft.
CRITIC_FILE = "05_critic.md"
FACTCHECK_FILE = "04_factcheck.json"
CRITIC_SCORES = ("hook", "curiosity", "tension", "rhythm", "payoff", "loop", "voice")


def parse_critic(text):
    """Scores, verdict and every reason a critic reply is incomplete."""
    text = str(text or "")
    scores = {}
    for m in re.finditer(r"(?im)\b(hook|curiosity|tension|rhythm|payoff|loop|voice)\b"
                         r"\s*[:\-]?\s*\**\s*(\d+(?:\.\d+)?)\s*/\s*10", text):
        scores[m.group(1).lower()] = float(m.group(2))
    m = re.search(r"(?im)^\s*VERDICT:\s*(PASS|FAIL)\b", text)
    verdict = m.group(1).upper() if m else ""
    problems = []
    missing = [s for s in CRITIC_SCORES if s not in scores]
    if missing:
        problems.append("critic reply is missing score(s): " + ", ".join(missing))
    if not verdict:
        problems.append("critic reply has no 'VERDICT: PASS|FAIL' line (truncated?)")
    return {"ok": not problems, "scores": scores, "verdict": verdict, "problems": problems}


def _critic_history(rdir, entry):
    """Append every critic reply to a history file: a rejected reply is still evidence."""
    path = os.path.join(rdir, "05_critic_history.jsonl")
    with open(path, "a", encoding="utf-8") as f:
        f.write(json.dumps(entry, ensure_ascii=False) + "\n")


def record_critic(rdir, text, reviewer, rewrite=False):
    """Persist a critic reply bound to the script hash it reviewed.

    A complete PASS is the only reply that can close a draft, but EVERY reply is
    written to 05_critic.md and to the history: a later FAIL must stop an earlier PASS
    from being reused (§D3)."""
    parsed = parse_critic(text)
    body = script_body(rdir)
    if not body:
        return {"ok": False, "error": "no 04_script.md to bind the critic record to"}
    at = lineage(rdir)["at"]
    _critic_history(rdir, {"at": at, "reviewer": reviewer, "verdict": parsed["verdict"],
                           "scores": parsed["scores"], "problems": parsed["problems"],
                           "script_hash": body_hash(body)})
    record = ("# 05_critic.md\n\n" + str(text).strip()
              + "\n\n## Record\n- Reviewer: %s\n- Script hash: %s\n- Recorded: %s\n"
              % (reviewer, body_hash(body), at))
    if rewrite:
        record += "- Rewrite note: %s\n" % str(rewrite)[:200]
    if not parsed["ok"]:
        record += "- Record rejected: %s\n" % "; ".join(parsed["problems"])[:300]
    write_json(os.path.join(rdir, "05_critic.parse.json"), parsed)
    with open(os.path.join(rdir, CRITIC_FILE), "w", encoding="utf-8") as f:
        f.write(record)
    if not parsed["ok"]:
        return {"ok": False, "written": True, "error": "; ".join(parsed["problems"]),
                "scores": parsed["scores"]}
    if parsed["verdict"] != "PASS":
        return {"ok": False, "written": True,
                "error": "critic verdict is FAIL: rewrite the script and get a new PASS "
                         "before the draft can close"}
    return {"ok": True, "scores": parsed["scores"], "verdict": "PASS"}


def _norm_claim(text):
    return " ".join(re.findall(r"[a-z0-9]+", str(text).lower()))


def record_factcheck(rdir, claims, reviewer, dispositions=None):
    """A source-linked fact-check record for ticket 04 with a per-sentence
    disposition ledger.

    Every sentence occurrence of THIS script must be explicitly disposed: a fact
    (needing an evidence row with an opened https source, a quoted snippet and a
    retrieval time), a scripture reference (needing the exact reference and text,
    bound to that sentence), or an opinion (explicitly labelled non-factual).
    Absence from any heuristic is never approval; the ledger is bound to the
    current script hash (§D3, R7)."""
    body = script_body(rdir)
    if not body:
        return {"ok": False, "error": "no 04_script.md to bind the fact-check to"}
    rows, problems = [], []
    for c in claims or []:
        if not isinstance(c, dict):
            return {"ok": False, "error": "each claim must be an object"}
        claim = str(c.get("claim") or "").strip()
        url = str(c.get("source_url") or "").strip()
        if not claim:
            return {"ok": False, "error": "a fact-check row with no claim text is not a record"}
        if not re.match(r"^https://\S+\.\S+", url):
            return {"ok": False, "error": "claim %r has no opened https source URL"
                                          % claim[:60]}
        if not str(c.get("occurrence") or "").strip():
            return {"ok": False, "error": "row for claim %r does not name the sentence "
                                          "occurrence (s<N>) it approves" % claim[:60]}
        if _norm_claim(claim) not in _norm_claim(body):
            problems.append("claim %r does not appear in the spoken script" % claim[:60])
        rows.append({"claim": claim, "occurrence": str(c.get("occurrence") or "").strip(),
                     "source_url": url,
                     "kind": str(c.get("kind") or "fact"),
                     "source_quote": str(c.get("source_quote")
                                         or c.get("quoted_snippet") or "")[:400],
                     "retrieved_at": str(c.get("retrieved_at") or "")})
    # The disposition ledger decides what was reviewed; nothing unreviewed passes.
    problems.extend(disposition_problems(body, rows, dispositions))
    # An "opened" source is evidenced by what the reviewer read, not by a URL shape.
    for r in claims or []:
        quote = str((r or {}).get("source_quote") or (r or {}).get("quoted_snippet") or "")
        if len(quote.strip()) < 20:
            problems.append("claim %r has no quoted snippet read off the source"
                            % str((r or {}).get("claim"))[:50])
        if not str((r or {}).get("retrieved_at") or "").strip():
            problems.append("claim %r records no retrieval time"
                            % str((r or {}).get("claim"))[:50])
    if problems:
        return {"ok": False, "error": "; ".join(problems[:4])}
    ledger = [d for d in (dispositions or []) if isinstance(d, dict)]
    write_json(os.path.join(rdir, FACTCHECK_FILE),
               {"reviewer": reviewer, "verdict": "PASS", "claims": rows,
                "dispositions": ledger,
                "script_hash": body_hash(body), "at": lineage(rdir)["at"]})
    return {"ok": True, "claims": len(rows), "dispositions": len(ledger)}


def _sentences(text):
    return [s.strip() for s in re.split(r"(?<=[.!?])\s+", str(text or "")) if s.strip()]


def disposition_problems(body, rows, dispositions):
    """The per-sentence disposition ledger: every sentence occurrence of THIS script
    is recorded fact, scripture or opinion, bound by occurrence id. Facts need an
    evidence row; scripture an exact reference and text; opinions an explicit
    non-factual label. A sentence with no disposition is unreviewed, not approved."""
    problems = []
    sentences = _sentences(body)
    smap = {("s%d" % i): _norm_claim(s) for i, s in enumerate(sentences, 1)}
    seen, fact_occs = set(), set()
    for d in dispositions or []:
        if not isinstance(d, dict):
            problems.append("each disposition must be an object with occurrence and kind")
            continue
        occ = str(d.get("occurrence") or "").strip()
        kind = str(d.get("kind") or "").strip().lower()
        if occ not in smap:
            problems.append("disposition names occurrence %s, which is not in the script"
                            % (occ or "?"))
            continue
        if occ in seen:
            problems.append("occurrence %s is recorded more than once" % occ)
            continue
        seen.add(occ)
        if kind == "fact":
            fact_occs.add(occ)
        elif kind == "scripture":
            ref = str(d.get("reference") or "").strip()
            text = str(d.get("text") or "").strip()
            if not ref or not text:
                problems.append("scripture disposition for %s records no exact "
                                "reference/text" % occ)
            elif _norm_claim(ref) not in smap[occ]:
                problems.append("scripture disposition for %s names a reference that is "
                                "not in that sentence" % occ)
        elif kind in ("opinion", "non-factual", "nonfactual"):
            pass
        else:
            problems.append("disposition for %s has no kind of fact, scripture or "
                            "opinion" % occ)
    missing = [("s%d" % i) for i in range(1, len(sentences) + 1)
               if ("s%d" % i) not in seen]
    if missing:
        problems.append("no disposition for sentence occurrence(s) %s: unreviewed is "
                        "not approved" % ", ".join(missing[:8]))
    row_occs = set()
    for r in rows:
        if not isinstance(r, dict):
            continue
        occ = str(r.get("occurrence") or "").strip()
        if not occ:
            problems.append("row for claim %r does not name the sentence occurrence "
                            "(s<N>) it approves" % str(r.get("claim"))[:60])
            continue
        if occ not in smap:
            problems.append("evidence row names occurrence %s, which is not in the script"
                            % occ)
            continue
        if occ in row_occs:
            problems.append("occurrence %s is covered more than once" % occ)
            continue
        row_occs.add(occ)
        if _norm_claim(r.get("claim")) != smap[occ]:
            problems.append("row for occurrence %s quotes a different sentence than the "
                            "script's" % occ)
        if occ not in fact_occs:
            problems.append("row for %s has no fact disposition" % occ)
    for occ in sorted(fact_occs - row_occs):
        problems.append("fact disposition for %s has no evidence row" % occ)
    for ref in scripture_refs(body):
        if not any(isinstance(d, dict) and str(d.get("kind") or "").lower() == "scripture"
                   and _norm_claim(str(d.get("reference") or "")) == _norm_claim(ref)
                   for d in dispositions or []):
            problems.append("scripture reference %r has no scripture disposition" % ref)
    return problems


SCRIPTURE_RE = re.compile(
    r"\b(?:Genesis|Exodus|Leviticus|Numbers|Deuteronomy|Joshua|Judges|Ruth|1\s?Samuel|"
    r"2\s?Samuel|1\s?Kings|2\s?Kings|1\s?Chronicles|2\s?Chronicles|Ezra|Nehemiah|Esther|"
    r"Job|Psalms?|Proverbs|Ecclesiastes|Song of (?:Solomon|Songs)|Isaiah|Jeremiah|"
    r"Lamentations|Ezekiel|Daniel|Hosea|Joel|Amos|Obadiah|Jonah|Micah|Nahum|Habakkuk|"
    r"Zephaniah|Haggai|Zechariah|Malachi|Matthew|Mark|Luke|John|Acts|Romans|"
    r"1\s?Corinthians|2\s?Corinthians|Galatians|Ephesians|Philippians|Colossians|"
    r"1\s?Thessalonians|2\s?Thessalonians|1\s?Timothy|2\s?Timothy|Titus|Philemon|"
    r"Hebrews|James|1\s?Peter|2\s?Peter|1\s?John|2\s?John|3\s?John|Jude|Revelation)"
    r"\s+\d{1,3}:\d{1,3}\b", re.I)


def scripture_refs(text):
    return [m.group(0) for m in SCRIPTURE_RE.finditer(str(text or ""))]


def review_problems(rdir):
    """Every reason the draft/engagement approval is not really recorded."""
    problems = []
    critic_path = os.path.join(rdir, CRITIC_FILE)
    if not os.path.isfile(critic_path):
        problems.append("critic record missing: no %s with a parsed verdict" % CRITIC_FILE)
    else:
        text = open(critic_path, encoding="utf-8").read()
        parsed = parse_critic(text)
        problems.extend(parsed["problems"])
        if parsed["verdict"] == "FAIL":
            problems.append("critic verdict is FAIL: the draft was never rewritten into a PASS")
        m = re.search(r"(?m)^- Script hash:\s*([0-9a-f]{64})", text)
        current = body_hash(script_body(rdir))
        if not m:
            problems.append("critic record is not bound to a script hash (stale-risk)")
        elif current and m.group(1) != current:
            problems.append("critic record is stale: it reviewed a different 04_script.md "
                            "(stale hash)")
        if not re.search(r"(?m)^- Reviewer:\s*\S+", text):
            problems.append("critic record has no reviewer id")
    fc_path = os.path.join(rdir, FACTCHECK_FILE)
    if not os.path.isfile(fc_path):
        problems.append("fact-check record missing: ticket 04 needs a source-linked "
                        "fact-check reviewer record (04_factcheck.json)")
    else:
        try:
            fc = json.load(open(fc_path, encoding="utf-8")) or {}
        except Exception:
            fc = {}
        if fc.get("verdict") != "PASS" or not fc.get("reviewer"):
            problems.append("fact-check record has no reviewer PASS")
        body_now = script_body(rdir)
        rows = fc.get("claims") if isinstance(fc.get("claims"), list) else []
        disps = fc.get("dispositions") if isinstance(fc.get("dispositions"), list) else None
        if disps is None:
            problems.append("fact-check record has no per-sentence disposition ledger")
            disps = []
        if rows and not all(re.match(r"^https://\S+\.\S+", str(c.get("source_url", "")))
                            for c in rows):
            problems.append("fact-check record has a claim with no opened https source URL")
        if body_now:
            problems.extend(disposition_problems(body_now, rows, disps))
        for c in rows:
            if len(str(c.get("source_quote") or "").strip()) < 20:
                problems.append("fact-check claim %r has no quoted source snippet"
                                % str(c.get("claim"))[:50])
            if not str(c.get("retrieved_at") or "").strip():
                problems.append("fact-check claim %r records no retrieval time"
                                % str(c.get("claim"))[:50])
        if not fc.get("script_hash"):
            problems.append("fact-check record is not bound to a script hash (unbound)")
        elif body_now and fc["script_hash"] != body_hash(body_now):
            problems.append("fact-check record is stale for the current 04_script.md")
    return problems


def draft_ready(rdir):
    """(ok, problems): may this draft close? QA on the approved body, a current
    script-bound critic PASS and a bound fact-check. A generic ticket PASS is not one."""
    problems, _ = lineage_problems(rdir)
    problems.extend(draft_script_problems(rdir))
    problems.extend(review_problems(rdir))
    qa_path = os.path.join(rdir, QA)
    if os.path.isfile(qa_path):
        try:
            qa = json.load(open(qa_path, encoding="utf-8")) or {}
        except Exception:
            qa = {}
        if qa.get("passed") is not True:
            problems.append("QA has not passed for the current draft")
    return (not problems), problems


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
    failures = list(res["failures"]) + draft_script_problems(rdir)
    warnings = list(res["warnings"])
    passed = (bool(res["passed"]) and not stale and not failures
              and (not has_existing or legacy_pass or hash_match))
    if stale:
        failures.append("QA is stale for the current 04_draft.json; run studio.py draft again first")
    elif has_existing and not passed and not res["failures"]:
        failures.append("QA has not passed; run studio.py draft again first")
    qa = {"passed": passed, "failures": failures, "warnings": warnings,
          "checks": res["checks"],
          "draft_hash": (existing.get("draft_hash") or "") if stale else sig}
    if existing.get("lineage"):
        qa["lineage"] = existing["lineage"]   # never wipe an approval on a re-check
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
