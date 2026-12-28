#!/usr/bin/env python3
"""Tests that the content studio follows the brief/draft instead of fixed counts, palettes or overlays.
Run: python3 tests/test_dynamic_workflow.py
Exit 0 all pass, 1 failure.
"""
import json, os, shutil, sys, tempfile
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, "scripts"))
import writer, design_html, build_shorts_pack, studio

def test_writer_prompts_are_dynamic():
    ci = writer.draft_instructions("carousel", "auto")
    assert "5 to 8" not in ci and "dark_amber" not in ci and "empty top third" not in ci
    assert "ANIMATION ANCHORS" in ci and "dynamically" in ci
    assert "4 to 6" not in writer.draft_instructions("x_thread", "auto")

def test_design_system_has_no_house_palette_or_cap():
    for bad in ("Bebas Neue", "Work Sans", "sharp red/amber", "Royal Blue", "1 to 10"):
        assert bad not in design_html.DESIGN_SYSTEM, bad

def test_design_count_follows_brief_and_draft():
    captured = {}
    def fake_call(system, user, **kw):
        payload = json.loads(user)
        # Only the design call carries slide_count; the critic call after it does not.
        if "slide_count" in payload:
            captured["tail"] = payload
        n = payload.get("slide_count")
        n = n if isinstance(n, int) else 3
        slides = "".join(f'<div class="slide" id="s{i}" data-name="s{i}" style="width:1080px;height:1350px"><p>{i}</p></div>' for i in range(1, n + 1))
        return ("<!doctype html><html><body>" + slides + "</body></html>", {"model": "test", "tier": "asap"})
    orig = design_html.writer.call_sail
    design_html.writer.call_sail = fake_call
    rid = "__test_dynamic_" + str(os.getpid())
    rdir = os.path.join(design_html.ROOT, "runs", rid)
    os.makedirs(rdir, exist_ok=True)
    try:
        brief = {"track": "personal", "format": "carousel", "slide_count": "auto", "color_mood": "auto", "visual": "pure_html", "idea": "test", "custom_style": "teal"}
        draft = {"slides": [{"headline": "x"}] * 6}
        json.dump(brief, open(os.path.join(rdir, "brief.json"), "w"))
        json.dump({"draft": draft}, open(os.path.join(rdir, "04_draft.json"), "w"))
        design_html.generate_design(rid, "4:5", "", True)
        assert captured["tail"]["slide_count"] == 6
        brief["slide_count"] = "12"
        json.dump(brief, open(os.path.join(rdir, "brief.json"), "w"))
        design_html.generate_design(rid, "4:5", "", True)
        assert captured["tail"]["slide_count"] == 12
        assert captured["tail"]["custom_style"] == "teal"
    finally:
        design_html.writer.call_sail = orig
        shutil.rmtree(rdir, ignore_errors=True)

def test_shorts_pack_dynamic_scenes_theme_overlays():
    draft = {"scenes": [{"visual": "v", "duration_s": 1.5} for _ in range(11)],
             "script": "word " * 60, "hashtags": ["#Dynamic"]}
    brief = {"palette": {"bg": "#102030", "accent": "#44ccaa", "accent_hue": 160}}
    sc = build_shorts_pack.split_scenes(draft, brief)
    assert len(sc) == 11
    pack = build_shorts_pack.make_ops("personal", brief, draft, sc)
    ops = {o["op"]: o for o in pack["ops"]}
    assert ops["patch_meta"]["patch"]["bg"] == "#102030"
    assert ops["set_overlays"]["items"] == []
    assert not build_shorts_pack.validate_ops(pack)

def test_default_theme_is_neutral_and_brief_wins():
    bg, accent, solid, hue, ink = build_shorts_pack._theme({}, {}, "personal")
    assert bg == "#0B0D12" and hue is None, (bg, accent, solid, hue)
    bg2, _, _, hue2, ink2 = build_shorts_pack._theme({"palette": {"bg": "#112233", "accent": "#ff0000"}}, {"palette": {"bg": "#445566", "accent": "#00ff00"}}, "personal")
    assert bg2 == "#112233" and hue2 == 0, (bg2, hue2)

def test_validate_ops_rejects_bad_numbers_without_crashing():
    pack = {"ops": [{"op": "set_captions", "style": {"y": "bad"}, "items": []},
                    {"op": "set_overlays", "items": [{"kind": "pill", "y": "bad"}]}]}
    errs = build_shorts_pack.validate_ops(pack)
    assert any("captions y" in e for e in errs)
    assert any("overlay y" in e for e in errs)

def test_caption_font_and_prompt_ratio_are_dynamic():
    draft = {"scenes": [{"visual": "v", "duration_s": 2.5}], "script": "hello world", "ratio": "4:5",
             "caption_font": "Georgia", "caption_style": {"y": 0.8}, "hashtags": ["#One"]}
    brief = {"ratio": "4:5"}
    sc = build_shorts_pack.split_scenes(draft, brief)
    pack = build_shorts_pack.make_ops("personal", brief, draft, sc)
    ops = {o["op"]: o for o in pack["ops"]}
    assert ops["set_captions"]["style"]["font"] == "Georgia"
    assert abs(ops["set_captions"]["style"]["y"] - 0.8) < 1e-6
    assert not build_shorts_pack.validate_ops(pack)

def test_writer_schema_has_hashtags_and_numeric_duration():
    sv = writer.draft_instructions("short_video", "auto")
    assert '"hashtags"' in sv and "duration_s must be a number" in sv and "40-65" not in sv
    assert '"hashtags"' in writer.draft_instructions("carousel", "auto")

def test_validate_ops_bad_anim_does_not_crash():
    pack = {"ops": [{"op": "add_track", "track": {"id": "t1", "anim": {"from": {"scale": "bad", "x": 0, "y": 0, "rot": 0, "opacity": 1}, "to": "nope"}, "transition": "bad"}}]}
    errs = build_shorts_pack.validate_ops(pack)
    assert errs and any("numbers" in e or "object" in e or "transition" in e for e in errs)

def test_overlay_clearance_uses_actual_caption_y():
    pack = {"ops": [
        {"op": "set_captions", "style": {"y": 0.6}, "items": []},
        {"op": "set_overlays", "items": [{"kind": "pill", "y": 0.11}, {"kind": "headline", "y": 0.65}]}]}
    errs = build_shorts_pack.validate_ops(pack)
    assert not any("caption clearance" in e for e in errs if "0.65" in e)
    assert any("overlay enters caption clearance" in e for e in errs)  # 0.65 collides with 0.6

def test_split_scenes_empty_duration_s_falls_back_to_duration():
    d = {"scenes": [{"visual": "v", "duration_s": None, "duration": 4.2}], "script": "x"}
    sc = build_shorts_pack.split_scenes(d, {})
    assert abs(sc[0]["duration"] - 4.2) < 1e-6

def test_short_video_captions_keep_hashtags():
    d = {"format": "short_video", "hook": "Hook", "caption": "Caption text", "hashtags": ["#One", "#Two"]}
    cap = studio.captions(d, "personal", {"hashtags": ["#Brief"]})
    assert cap["tiktok"].endswith("#Brief")

def test_range_count_scales_budget():
    # simulate design_html budget logic via generate_design monkeypatch
    captured = {}
    def fake_call(system, user, **kw):
        payload = json.loads(user)
        # Only the design call carries slide_count; the critic call after it does not.
        if "slide_count" in payload:
            captured["tail"] = payload; captured["max_tokens"] = kw.get("max_tokens")
        return ("<!doctype html><html><body><div class=\"slide\" id=\"s1\"></div></body></html>", {"model": "test", "tier": "asap"})
    orig = design_html.writer.call_sail; design_html.writer.call_sail = fake_call
    rid = "__test_range_" + str(os.getpid()); rdir = os.path.join(design_html.ROOT, "runs", rid); os.makedirs(rdir, exist_ok=True)
    try:
        json.dump({"track": "personal", "format": "carousel", "slide_count": "8-12", "color_mood": "auto", "visual": "pure_html", "idea": "t"}, open(os.path.join(rdir, "brief.json"), "w"))
        json.dump({"draft": {}}, open(os.path.join(rdir, "04_draft.json"), "w"))
        design_html.generate_design(rid, "4:5", "", True)
        assert captured["tail"]["html_budget_kb"] > 12, captured["tail"].get("html_budget_kb")
    finally:
        design_html.writer.call_sail = orig; shutil.rmtree(rdir, ignore_errors=True)

def test_theme_ink_and_caption_colours_follow_light_palette():
    draft = {"scenes": [{"visual": "v", "duration_s": 2.0}], "script": "hello there"}
    brief = {"palette": {"bg": "#F5F0E6", "accent": "#2255AA", "ink": "#222222"}}
    sc = build_shorts_pack.split_scenes(draft, brief)
    pack = build_shorts_pack.make_ops("personal", brief, draft, sc)
    ops = {o["op"]: o for o in pack["ops"]}
    track = next(o["track"] for o in pack["ops"] if o["op"] == "add_track")
    assert track["card"]["textColor"] == "#222222"
    assert ops["set_captions"]["style"]["color"] == "#222222"
    assert "245,240,230" in ops["set_captions"]["style"]["bg"]

def test_brief_palette_replaces_stale_draft_palette():
    draft = {"palette": {"bg": "#000000", "accent": "#00aa00", "accent_solid": "#00aa00"}}
    brief = {"palette": {"bg": "#ffffff", "accent": "#aa0000"}}
    bg, accent, solid, hue, ink = build_shorts_pack._theme(brief, draft, "personal")
    assert bg == "#ffffff" and accent == "#aa0000" and solid == "#aa0000" and hue == 0

def test_render_html_qa_allows_more_than_10_slides():
    import render_carousel
    slides = [f'<div class="slide" id="s{i}"></div>' for i in range(1, 13)]
    res = render_carousel.html_qa("<svg></svg>", slides, "personal")
    assert not any("slide count" in x for x in res["issues"]), res

def test_transitions_string_is_parsed_not_chars():
    draft = {"scenes": [{"visual": "v", "duration_s": 2.0}, {"visual": "v2", "duration_s": 2.0}], "script": "hi there"}
    brief = {"transitions": "fade,zoom"}
    sc = build_shorts_pack.split_scenes(draft, brief)
    pack = build_shorts_pack.make_ops("personal", brief, draft, sc)
    transitions = [o["track"]["transition"]["type"] for o in pack["ops"] if o["op"] == "add_track"]
    assert transitions == ["fade", "zoom"], transitions

def test_writer_ratio_not_fixed_in_schema():
    ci = writer.draft_instructions("carousel", "auto")
    assert "3:4 for stills" not in ci and "9:16 for video" not in ci
    assert "ratio requested in the brief" in ci

def test_explicit_empty_overlays_and_bad_transition_items():
    draft = {"scenes": [{"visual": "v", "duration_s": 2.0}], "script": "hello there",
             "overlays": [{"kind": "pill", "y": 0.11}], "transitions": [{"bad": 1}, "fade"]}
    brief = {"overlays": []}
    sc = build_shorts_pack.split_scenes(draft, brief)
    pack = build_shorts_pack.make_ops("personal", brief, draft, sc)
    ops = {o["op"]: o for o in pack["ops"]}
    assert ops["set_overlays"]["items"] == []
    trs = [o["track"]["transition"]["type"] for o in pack["ops"] if o["op"] == "add_track"]
    assert trs == ["fade"], trs

def test_long_caption_keeps_hashtags():
    body = "word " * 100
    d = {"format": "short_video", "hook": "Hook", "caption": body.strip(), "hashtags": ["#Alpha", "#Beta"]}
    cap = studio.captions(d, "personal", {})
    assert len(cap["tiktok"]) <= 280 and cap["tiktok"].endswith("#Alpha #Beta")
    d2 = {"format": "carousel", "slides": [{"headline": "H" * 300, "subline": ""}], "hashtags": ["#Alpha", "#Beta"]}
    cap2 = studio.captions(d2, "personal", {})
    assert len(cap2["tiktok"]) <= 300 and cap2["tiktok"].endswith("#Alpha #Beta")

def test_long_scene_duration_not_clamped_and_cap_opt_in():
    d = {"scenes": [{"visual": "v", "duration_s": 30.0}], "script": "hello"}
    sc = build_shorts_pack.split_scenes(d, {})
    assert abs(sc[0]["duration"] - 30.0) < 1e-6
    sc2 = build_shorts_pack.split_scenes(d, {"max_scene_sec": 10})
    assert abs(sc2[0]["duration"] - 10.0) < 1e-6

def test_x_thread_explicit_count_and_auto_tweets():
    captured = {}
    def fake_call(system, user, **kw):
        payload = json.loads(user)
        # Only the design call carries slide_count; the critic call after it does not.
        if "slide_count" in payload:
            captured["tail"] = payload
        return ("<!doctype html><html><body><div class=\"slide\" id=\"s1\"></div></body></html>", {"model": "t", "tier": "asap"})
    orig = design_html.writer.call_sail; design_html.writer.call_sail = fake_call
    rid = "__test_x_" + str(os.getpid()); rdir = os.path.join(design_html.ROOT, "runs", rid); os.makedirs(rdir, exist_ok=True)
    try:
        json.dump({"track": "personal", "format": "x_thread", "slide_count": "auto", "color_mood": "auto", "visual": "pure_html", "idea": "t"}, open(os.path.join(rdir, "brief.json"), "w"))
        json.dump({"draft": {"tweets": ["a", "b", "c"]}}, open(os.path.join(rdir, "04_draft.json"), "w"))
        design_html.generate_design(rid, "4:5", "", True)
        assert captured["tail"]["slide_count"] == 3, captured["tail"]["slide_count"]
    finally:
        design_html.writer.call_sail = orig; shutil.rmtree(rdir, ignore_errors=True)

def test_image_prompt_uses_draft_caption_y():
    draft = {"scenes": [{"visual": "v", "duration_s": 2.0}], "script": "hello world", "caption_style": {"y": 0.6}, "visual": "ai_art_prompt"}
    brief = {"visual": "ai_art_prompt"}
    import tempfile, pathlib
    # test band calculation indirectly by reading generated prompts via make_ops? Function is inside main; skip heavy, just verify cap y chosen logic via split? Use a tiny run of build_shorts_pack main with temp run.
    rid = "__test_band_" + str(os.getpid())
    rdir = os.path.join(ROOT, "runs", rid); os.makedirs(rdir, exist_ok=True)
    try:
        json.dump({"run_id": rid, "draft": draft}, open(os.path.join(rdir, "04_draft.json"), "w"))
        json.dump(brief, open(os.path.join(rdir, "brief.json"), "w"))
        import subprocess
        subprocess.run([sys.executable, os.path.join(ROOT, "scripts", "build_shorts_pack.py"), "--run-id", rid], check=True, capture_output=True)
        txt = open(os.path.join(rdir, "shorts", "image_prompts.txt")).read()
        assert "0.50-0.72" in txt, txt
    finally:
        shutil.rmtree(rdir, ignore_errors=True)

def test_studio_render_9x16_handoff():
    import subprocess, struct
    if not shutil.which("chromium"):
        print("SKIP no chromium"); return
    out = subprocess.check_output([sys.executable, os.path.join(ROOT, "scripts", "studio.py"), "new",
                                   "--track", "personal", "--slot", "2",
                                   "--idea", f"Ratio handoff test {os.getpid()} about steady hands",
                                   "--format", "carousel", "--count", "1", "--ratio", "9:16",
                                   "--style", "fresh teal and cream"], text=True)
    rid = json.loads(out)["run_id"]; rdir = os.path.join(ROOT, "runs", rid)
    try:
        draft = {"format": "carousel", "track": "personal", "hook": "You can start again today with one small step.",
                 "hook_index": 1, "visual_mode": "auto",
                 "slides": [{"headline": "Start small today", "subline": "One small step is enough to begin again with a calm heart.",
                             "image_prompt": "3:4 editorial scene with soft light and calm negative space at the top, no text, no logos",
                             "visual_mode": "auto"}]}
        json.dump({"dry_run": False, "exa": {"keywords": [], "news": [], "quotes": []}, "monid": {}}, open(os.path.join(rdir, "02_facts.json"), "w"))
        subprocess.run([sys.executable, os.path.join(ROOT, "scripts", "studio.py"), "draft", rid, "--hook", "1",
                        "--external-draft", json.dumps(draft)], check=True, capture_output=True, text=True)
        html = ('<!doctype html><html><head><style>*{box-sizing:border-box;margin:0;padding:0}body{margin:0;background:#111}</style></head><body>'
                '<div class="slide" id="s1" data-name="slide-1" style="width:1080px;height:1920px;position:relative;overflow:hidden;background:#e8f0ec;color:#123c3a;font-family:Arial">'
                '<div style="position:absolute;left:70px;top:90px;font-size:64px;font-weight:700">Start small today</div>'
                '<div style="position:absolute;left:70px;top:240px;font-size:32px">One small step is enough to begin again with a calm heart.</div>'
                '<div style="position:absolute;left:70px;right:70px;top:600px;height:700px;background:#123c3a;color:#e8f0ec;padding:40px;font-size:34px">A large calm block fills the middle and lower slide so the layout stays balanced and readable on a tall phone screen.</div>'
                '<div style="position:absolute;left:70px;bottom:70px;font-size:28px">@thefranklinseb</div></div></body></html>')
        ep = os.path.join(rdir, "ext.html"); open(ep, "w").write(html)
        r = subprocess.run([sys.executable, os.path.join(ROOT, "scripts", "studio.py"), "render", rid, "--preview",
                            "--ratio", "9:16", "--external-design", ep], capture_output=True, text=True)
        assert r.returncode == 0, r.stdout[-500:] + r.stderr[-500:]
        res = json.loads(r.stdout)
        png = res["files"][0]
        with open(png, "rb") as f:
            head = f.read(24)
        w, h = struct.unpack(">II", head[16:24])
        assert (w, h) == (2160, 3840), (w, h)
    finally:
        shutil.rmtree(rdir, ignore_errors=True)
        # remove any history row written for this test
        hp = os.path.join(ROOT, "state", "personal", "history.jsonl")
        if os.path.exists(hp):
            keep = [l for l in open(hp).read().splitlines() if f"Ratio handoff test {os.getpid()}" not in l]
            open(hp, "w").write("\n".join(keep) + ("\n" if keep else ""))

def test_short_video_ratio_override_reaches_pack_and_prompts():
    import subprocess
    rid = "__test_ratio_" + str(os.getpid()); rdir = os.path.join(ROOT, "runs", rid); os.makedirs(rdir, exist_ok=True)
    try:
        draft = {"format": "short_video", "hook": "Hook line", "script": "One short line for the test.",
                 "visual_mode": "ai_art_prompt", "scenes": [{"visual": "calm room", "duration_s": 2.5}]}
        brief = {"track": "personal", "format": "short_video", "ratio": "4:5", "visual": "ai_art_prompt"}
        json.dump({"draft": draft}, open(os.path.join(rdir, "04_draft.json"), "w"))
        json.dump(brief, open(os.path.join(rdir, "brief.json"), "w"))
        r = subprocess.run([sys.executable, os.path.join(ROOT, "scripts", "build_shorts_pack.py"), "--run-id", rid, "--ratio", "9:16"], capture_output=True, text=True)
        assert r.returncode == 0, r.stdout + r.stderr
        ops = json.load(open(os.path.join(rdir, "shorts", "videen_ops.json")))
        meta = next(o for o in ops["ops"] if o["op"] == "patch_meta")
        assert meta["patch"]["ratio"] == "9:16", meta["patch"]["ratio"]
        prompts = open(os.path.join(rdir, "shorts", "image_prompts.txt")).read()
        assert "Scene 01 (9:16" in prompts, prompts
        assert json.loads(r.stdout)["ratio"] == "9:16"
    finally:
        shutil.rmtree(rdir, ignore_errors=True)

def test_flow_captions_use_dynamic_tags_and_ratio_source():
    src = open(os.path.join(ROOT, "scripts", "flow.py")).read()
    assert "#Christiantok" not in src and "#TrixelTech" not in src
    assert 'ratio = "1:1"' not in src
    assert 'build_shorts_pack.py", ["--run-id", rid, "--ratio", ratio]' in src
    assert 'import studio as _studio' in src

def test_intent_range_count_not_capped():
    import ast, re as _re
    src = open(os.path.join(ROOT, "scripts", "intent.py")).read()
    tree = ast.parse(src)
    fn_node = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "_slides_from_copy")
    ns = {"re": _re}
    exec(compile(ast.Module(body=[fn_node], type_ignores=[]), "intent_snippet", "exec"), ns)
    fn = ns["_slides_from_copy"]
    copy = " ".join(f"Sentence number {i} has a complete thought here." for i in range(1, 13))
    slides = fn(copy, "11-12")
    assert len(slides) == 12, len(slides)
    slides2 = fn(copy, "auto")
    assert len(slides2) >= 1 and len(slides2) <= 12

def test_fps_res_are_normalized_before_validation():
    draft = {"scenes": [{"visual": "v", "duration_s": 2.0}], "script": "hello there"}
    brief = {"fps": 60, "res": "4k"}
    sc = build_shorts_pack.split_scenes(draft, brief)
    pack = build_shorts_pack.make_ops("personal", brief, draft, sc)
    meta = next(o for o in pack["ops"] if o["op"] == "patch_meta")["patch"]
    assert meta["fps"] in (24, 30) and meta["res"] in ("720p", "1080p"), meta
    assert not build_shorts_pack.validate_ops(pack)

def test_default_short_video_ratio_is_9x16():
    assert studio.resolve_render_ratio("", {}, {"format": "short_video"}) == "9:16"
    assert studio.resolve_render_ratio("", {"ratio": "4:5"}, {"format": "short_video"}) == "4:5"
    assert studio.resolve_render_ratio("", {}, {"format": "short_video", "ratio": "16:9"}) == "16:9"
    assert studio.resolve_render_ratio("", {}, {"format": "carousel"}) == "1:1"
    assert studio.resolve_render_ratio("3:4", {"ratio": "4:5"}, {"format": "carousel"}) == "3:4"

def test_caption_word_and_duration_caps_are_not_hardcoded():
    words = " ".join(f"w{i}" for i in range(60))
    draft = {"format": "short_video", "hook": "H", "caption": "cap", "script": words,
             "scenes": [{"visual": "v", "duration_s": 30.0}], "caption_words": 30}
    brief = {"caption_words": 30}
    sc = build_shorts_pack.split_scenes(draft, brief)
    pack = build_shorts_pack.make_ops("personal", brief, draft, sc)
    caps = next(o for o in pack["ops"] if o["op"] == "set_captions")["items"]
    assert len(caps[0]["text"].split()) == 30, caps[0]["text"]
    assert caps[0]["end"] - caps[0]["start"] > 2.6, caps[0]

def test_theme_alias_keys_override_draft_and_invalidate_ink():
    draft = {"palette": {"bg": "#000000", "ink": "#ff00ff"}}
    brief = {"background": "#ffffff"}
    bg, accent, solid, hue, ink = build_shorts_pack._theme(brief, draft, "personal")
    assert bg == "#ffffff", bg
    assert ink == "#111111", ink  # stale draft ink cleared, contrast fallback used

def test_invalid_ratio_normalized_in_make_ops():
    draft = {"scenes": [{"visual": "v", "duration_s": 2.0}], "script": "hello there", "ratio": "4:3"}
    brief = {"ratio": "4:3"}
    sc = build_shorts_pack.split_scenes(draft, brief)
    pack = build_shorts_pack.make_ops("personal", brief, draft, sc)
    meta = next(o for o in pack["ops"] if o["op"] == "patch_meta")["patch"]
    assert meta["ratio"] in build_shorts_pack.design_html.RATIO_DIMS, meta["ratio"]
    assert not build_shorts_pack.validate_ops(pack)

def test_resolve_render_ratio_normalizes_invalid_and_prompts_use_it():
    assert studio.resolve_render_ratio("4:3", {}, {"format": "short_video"}) == "9:16"
    assert studio.resolve_render_ratio("", {"ratio": "4:3"}, {"format": "carousel"}) == "1:1"
    rid = "__test_badratio_" + str(os.getpid()); rdir = os.path.join(ROOT, "runs", rid); os.makedirs(rdir, exist_ok=True)
    try:
        draft = {"format": "short_video", "hook": "Hook", "script": "One short line.", "visual_mode": "ai_art_prompt",
                 "scenes": [{"visual": "room", "duration_s": 2.0}]}
        brief = {"track": "personal", "format": "short_video", "ratio": "4:3", "visual": "ai_art_prompt"}
        json.dump({"draft": draft}, open(os.path.join(rdir, "04_draft.json"), "w"))
        json.dump(brief, open(os.path.join(rdir, "brief.json"), "w"))
        import subprocess
        r = subprocess.run([sys.executable, os.path.join(ROOT, "scripts", "build_shorts_pack.py"), "--run-id", rid], capture_output=True, text=True)
        assert r.returncode == 0, r.stdout + r.stderr
        assert json.loads(r.stdout)["ratio"] == "9:16"
        assert "Scene 01 (9:16" in open(os.path.join(rdir, "shorts", "image_prompts.txt")).read()
    finally:
        shutil.rmtree(rdir, ignore_errors=True)

def test_pill_overlay_not_forced_to_top_zone():
    pack = {"ops": [
        {"op": "set_captions", "style": {"y": 0.78}, "items": []},
        {"op": "set_overlays", "items": [{"kind": "pill", "y": 0.4}, {"kind": "pill", "y": 1.2}]}]}
    errs = build_shorts_pack.validate_ops(pack)
    assert not any("0.4" in e or "top safe" in e for e in errs), errs
    assert any("out of frame" in e for e in errs), errs

def test_image_prompt_caption_band_clamped_and_tags_never_cut():
    rid = "__test_bandclamp_" + str(os.getpid()); rdir = os.path.join(ROOT, "runs", rid); os.makedirs(rdir, exist_ok=True)
    try:
        draft = {"format": "short_video", "hook": "H", "script": "One line.", "visual_mode": "ai_art_prompt",
                 "scenes": [{"visual": "room", "duration_s": 2.0}], "caption_style": {"y": 0.2}}
        brief = {"track": "personal", "format": "short_video", "ratio": "9:16", "visual": "ai_art_prompt"}
        json.dump({"draft": draft}, open(os.path.join(rdir, "04_draft.json"), "w"))
        json.dump(brief, open(os.path.join(rdir, "brief.json"), "w"))
        import subprocess
        subprocess.run([sys.executable, os.path.join(ROOT, "scripts", "build_shorts_pack.py"), "--run-id", rid], check=True, capture_output=True)
        txt = open(os.path.join(rdir, "shorts", "image_prompts.txt")).read()
        assert "0.50-0.62" in txt and "0.50-0.32" not in txt, txt
    finally:
        shutil.rmtree(rdir, ignore_errors=True)
    tags = "tags " + " ".join(f"#Tag{i}" for i in range(40))
    out = studio._with_tags("body text", tags, 80)
    assert len(out) <= 80
    for tok in out.split():
        if tok.startswith("#"): assert tok in tags.split(), tok

def test_inline_long_caption_keeps_whole_tags_and_exact_limit_tags():
    body = "word " * 80
    cap = (body + "#InlineOne #InlineTwo").strip()
    d = {"format": "short_video", "hook": "H", "caption": cap}
    out = studio.captions(d, "personal", {})["tiktok"]
    assert len(out) <= 280 and out.endswith("#InlineOne #InlineTwo"), (len(out), out[-40:])
    exact = " ".join(f"#T{i}" for i in range(4))
    # choose a limit exactly equal to the joined tags length
    lim = len(exact)
    out2 = studio._with_tags("body", exact, lim)
    assert out2 == exact, out2

def test_brief_tags_do_not_cut_inline_trailing_tags():
    body = "word " * 56
    cap = (body + "#InlineOne #InlineTwo").strip()
    d = {"format": "short_video", "hook": "H", "caption": cap}
    out = studio.captions(d, "personal", {"hashtags": ["#BriefTag"]})["tiktok"]
    assert len(out) <= 280
    # either both inline tags survive or whole tags are dropped, never a partial "#Inli"
    for tok in out.split():
        if tok.startswith("#"):
            assert tok in {"#InlineOne", "#InlineTwo", "#BriefTag"}, tok
    assert out.endswith("#BriefTag"), out[-60:]

def test_captions_hashtags_dynamic():
    d = {"format": "carousel", "slides": [{"headline": "H", "subline": "S"}]}
    assert studio.captions(d, "personal", {"pillar": "ai_and_christianity"})["tiktok"] == "H"
    assert studio.captions(d, "personal", {"hashtags": ["#Custom"]})["tiktok"].endswith("#Custom")

if __name__ == "__main__":
    fns = [v for k, v in sorted(globals().items()) if k.startswith("test_") and callable(v)]
    for fn in fns:
        fn(); print("PASS", fn.__name__)
    print("ALL", len(fns), "TESTS PASS")
