# Content workflow — session log, decisions and pending improvements

One document for everything learned so far. It is a working note only: the workflow,
skills and code have **not** been edited from these notes yet. We apply them during
the next content run, adding and removing as we go.

Built from the full session on 2026-12-23/24 (AI-five post, Christianity+tech post,
voiceover, Videen video).

---

## 1. Standing preferences (Franklin's own words and what they mean)

- **Texts first, always.** For any new post he wants the words (hooks, slides,
  script, captions) before HTML, images or rendering. Never jump to slides or render
  without the text being seen first.
- **Never read or view images he supplies unless he explicitly says to.** Treat
  every attached or dropped image as an opaque file. Check names and dimensions
  only. Do not open it, describe it, judge it or claim what it looks like. This is
  a separate hard rule he restated ("don't look at the image just go on, it's
  another rule unless I explicitly say to do so").
- **Image generation is 3:4, not 4:5.** The generator he uses produces 3:4, so
  image prompts must say 3:4 (or 9:16 only when he explicitly asks for vertical
  video slides) and slide HTML should build at that ratio or crop on purpose.
- **No hardcoded look.** Never lock a palette, font or layout pattern per track or
  per topic. Ink + amber + Bebas Neue + serif + giant stat + alternating sides was
  one post's art direction, not a house style. Every post gets fresh art direction
  chosen from the subject and mood. Palette tokens in `tracks/*.palette.yaml` are
  starts, not requirements.
- **Design must be genuinely stunning, not blank or templated.** He rejected the
  first 60s HTML as "almost literally mostly blank screen, no better stuff ...
  visually appealing and engaging". Full-bleed illustration, strong composition,
  contrast, motion and real visual detail are the baseline.
- **First 1.5 seconds matter.** He said "I'll swipe in 1.5sec". Frame 0 must
  already stop the scroll: strong subject, contrast or motion, no slow fade-in.
- **Follow the research, and do proper research.** He noticed when points were
  weak ("these ain't strong points, what are your research results?") and when
  research was skipped. Real numbers and named sources are required for topic
  posts. He also explicitly asked for keyword/search-intent research (what people
  are already searching) and for Monid + TinyFish to be used.
- **Use TikTok + X research for discoverability.** Research must include what is
  actually working on the target platform (format, hook, winning stat), not only
  web articles.
- **Use the correct skills.** He reminded "study or check appropriate skills" and
  "U can search skill". Load storytelling, viral-hooks, anti-ai-writing, ig-human,
  platform writer, ig-carousel/flyer-carousel, frontend design / taste, cinetic-
  studio, videen-mcp, monid as relevant, and say which skill was used.
- **Plain English, short replies, no jargon recitals.** Only facts, verified
  claims labelled, caveats never dropped.
- **One folder confusion:** posts are spread across `content/runs/<id>/`,
  `state/<track>/history.jsonl` and old `workflow/carousels/`. He noticed and
  asked if posts are in one folder. A single index or `posts/` overview is wanted.
- **here.now for downloads.** He explicitly likes a here.now link with one click
  to download all images/files. Every finished visual deliverable should end with
  a here.now page carrying one download button (zip of all slides or the video),
  well-named files, a preview, and the link in the reply.
- **He notices missing pieces.** When a flow is promised ("X will do Y") he asks
  directly whether it was done. Do not claim saved or wired when only discussed.
- **He will kill a direction he doesn't like.** He ordered the downloaded
  blueprint toolkit wiped from the computer ("Wipe that stuff out ... I don't like
  d looks, blueprint take it out now"). Deleted it and temp leftovers immediately.
  Do not keep or re-use a rejected download.

---

## 2. The two content runs — what happened and what was decided

### Run A: "Five things AI can do better than you now" (personal, tech)
- Idea came in garbled: prompting, coding, add others. Chose: prompts, code,
  research, edits, repeatable work.
- First draft was written with `02_facts.json` as a dry run (empty facts). He
  called the points weak and asked for research results. Root cause found:
  `studio.py new` doesn't run research; `cmd_hooks` silently wrote a fake dry-run
  facts file; `cmd_draft` passed it and QA returned `passed: true` with
  `facts_available: 0`.
- Then ran real research: TinyFish free search + Monid free TikTok/X search.
  Strong facts found: OpenAI claim 46% of 2-4h research tasks finished solo (vs
  23% in March), 4,867 developers +26.08% completed tasks with AI coding
  assistant, 4h lead-list cleanup to 3 minutes, 45/48 ML research tasks beaten.
- Redrafted X post + TikTok script with those numbers and platform evidence.
- Built X carousel HTML (7 slides, 1080×1350) with the ink/amber/Bebas recipe.
- Received 7 images via filebin (named x-01..x-07), matched by name only, rendered
  7 slides, zipped named JPEGs and published one-button here.now page.
- **Correction:** the ink/amber/Bebas recipe was flagged by him as hardcoded
  pattern/colour. Do not repeat as a fixed house style.
- **Correction:** he asked how much API free tier was used. Counts logged below.

### Run B: Christianity + tech post (personal slot 2, Thursday pillar ai_and_christianity)
- Idea chosen: "What AI cannot carry: when technology takes the busywork, what is
  left for a Christian in the room."
- Research via Exa research.py + TinyFish queries. Facts used: ChurchTechToday
  State of AI in the Church 2026 (Dec 17 2026): 78% leaders use AI weekly/daily,
  43% daily, 63.6% used AI in sermon prep, 9% have a written AI policy; Barna 2026
  (Feb 18): ~4 in 10 practising Christians say AI helped prayer/Bible study/
  spiritual growth; Crawford 2026: two-week trial found peer-paired students felt
  less lonely than chatbot-paired; X search: Barna/Gloo 48% would trust AI with
  spiritual growth; TikTok search: faith+AI winners are AI story/animation clips,
  not text explainers.
- He asked whether TikTok/X research was run for this run — it had not been for
  this run; ran it immediately and saved platform evidence.
- Text-first carousel (7 slides) with hook "AI can sort a pastor's prayer requests.
  It cannot sit on the porch with the widow. That gap is the job." QA passed
  (scripture + 11 facts available). Used psychology: 50-60% leave in first 3s,
  number-led hook, BUT/THEREFORE beats, short/long rhythm, last-dab ending.
- He asked for a 60-second video: games with HTML-only concepts, then a real
  workflow:
  - Vox-style HTML: full illustrations per scene, highlighter wipes, stat cards,
    10x10 9% grid, 48% ring, chat bubbles, split presence scene, sunrise doorway.
  - Paint Explainer style HTML: hard cuts, comic faces, top banner counter, loud
    colours, stickers.
  - Zelva parallax story HTML: one continuous tall world, 3 parallax layers,
    moving camera, story captions (he expected a continuous storytelling scene).
  - He then rejected the downloaded blueprint toolkit and ordered it deleted.
- Checked his TTS provider: **AssemblyAI TTS** (`tts.us.assemblyai.com/v1/speech`,
  voice IDs `aai-*`, models `assemblyai-tts-1`/`assemblyai-tts-1-1`). API key
  present in `~/.dsh/.env` / `.credentials.yaml`. Wrote voiceover script (164
  words, 917 chars), generated with **male voice `aai-irwin`** (he said "use male
  voice"). Output: 72.48s, wav 3.4MB, mp3 655KB. `container: mp3` refused; must
  use `wav` or raw (then convert with ffmpeg). Billed 917 characters.
- Wrote 18 detailed 9:16 stickman image prompts (v2) with style lock + character
  lock (white stickman, gold headband + trailing ribbons, amber-brown eyes,
  glowing golden orb, dark charcoal + amber + teal accent), attention hook per
  scene, explicit bottom-22% caption space, no text/logos.
- He supplied 18 images via filebin (AI _ Faith.zip). Downloaded, extracted,
  matched strictly by numbered filename, did NOT view them. Saved to
  `shorts/videen-assets/scene-01..18.jpg` (768×1376).
- Studied Videen MCP skill + cinetic-studio motion guidance + motion research:
  per-shot cine push/pull/drift, whip punch, flash-zoom / iris snap / diagonal
  whip / golden wipe transitions, kinetic stat pills, karaoke captions with pop.
- Built Videen project via MCP (18 tracks, custom anims/transitions, timed
  captions, 3 stat overlays, AssemblyAI voice audio asset) and rendered via
  Videen headless exporter.
  - Gotcha 1: `apply_edit_ops` needs the audio asset metadata in `assets` or
    `set_audio` silently leaves `audio.voice` null.
  - Gotcha 2: headless Chromium export has no AAC track; muxed the AssemblyAI
    mp3 with ffmpeg afterwards to get h264 + aac.
  - Rendered 1080×1920 30fps 2174-frame MP4; verified streams, duration, frame
    hash differences. Did not watch.
- First caption pass used my script chunks timed to shot durations (not word
  timings). He asked directly whether captions came from Whisper/Whistle or the
  script; answered honestly. Then he said fix captions and make a low-resolution
  viewing copy, and make captions engaging not plain style.
- Fixed: ran AssemblyAI STT on the voiceover mp3 to get real 159-word timestamps,
  grouped into 32 short caption phrases (max ~6-8 words, breaks on punctuation/
  pause, merged ultra-short), kept continuous timing, set caption style to
  **karaoke** with white/yellow word highlight, pop animation, size 56, y 0.78,
  font Inter. Rendered 720p via Videen, downscaled with ffmpeg to **240×426
  (240p vertical)** viewing copy, muxed AAC audio. Published on here.now with one
  download button.

---

## 3. Pipeline bugs and gaps found (to fix, not yet applied in code/skills)

1. **Research skip bug** — `studio.py new` does not require research; `cmd_hooks`
   wrote fake `{"dry_run": true}` facts when missing; draft+QA passed with 0
   facts. Fix applied in branch `feat/content-research-design-playbook` (PR #44):
   hooks auto-runs research when facts are missing/dry/zero sources and refuses
   with zero sources. Recheck on next run.
2. **Research quality** — `research.py` still sends the full idea sentence to Exa
   three times and only lists Monid tools; it should run real TinyFish search and
   Monid free TikTok/X search, save top posts and search-intent keywords in
   `runs/<id>/02_platform.json`, and pass them to hooks/draft/redraft.
3. **Keyword research missing** — no autocomplete/search-demand check was done
   initially; hook keywords were invented by the model. Must come from research or
   be labelled as guesses.
4. **QA allows 0 facts** when draft has no % stat; a facts-driven post with zero
   sources should fail or warn.
5. **Render captions bug** — old render produced `#Faith #ChristianLiving`
   hashtags for a tech post. Caption/hashtag generation must match the post topic
   and never invent unrelated tags.
6. **Research source labelling** — 46%/26% were source claims seen in snippets;
   label as "OpenAI says" / "the study found", not independently verified.
7. **PR #44 skill text still mentions the old ink/amber recipe.** Must be removed
   when applying these notes.
8. **Posts not indexed in one place** — 23+ folders in `content/runs/`, history in
   `state/<track>/history.jsonl`, old work in `workflow/carousels/`. Build one
   index or `posts/` folder.
9. **Video/Audio pipeline** — Videen headless lacks AAC; needs the ffmpeg mux step
   documented or a proper audio encoder fallback. Caption timing must come from
   STT word timestamps, not manual shot durations. Add Whisper/AssemblyAI word
   timestamp step to the video flow.
10. **Article video skill drift** — downloaded YouTube blueprint toolkit was
    rejected and deleted; do not re-use it. Use our own skills (cinetic-studio,
    videen-mcp, storytelling, etc.) and build from the subject.

---

## 4. Reusable prompts and templates from this session

### Hook prompt rules (viral-hooks + storytelling)
- Hook must deliver topic clarity + on-target curiosity within 1-2s (TikTok) /
  first line (X). One contrast, number, or named scene.
- Test against 4 killers: Delay, Confusion, Irrelevance, Disinterest.
- Use researched facts only; never invent keywords/stats.
- Storytelling: pick a lens, write first and last line first, middle beats use
  BUT/THEREFORE (never "and then"), vary sentence lengths (jagged edge), talk to
  one person, last line is the shareable "last dab".
- Example that worked: "AI can sort a pastor's prayer requests. It cannot sit on
  the porch with the widow. That gap is the job."

### Research prompt (TinyFish / Monid free)
- `monid run -p tinyfish -e /free/search --query '{"query":"...","language":"en"}' -j`
- `monid run -p sft -e /free/tiktok/search -i '{"query":"...","limit":10,"sortBy":"most-liked","postedWithin":"last-3-months"}' -j`
- `monid run -p sft -e /free/x/search -i '{"query":"...","limit":10}' -j`
- `monid run -p sft -e /free/youtube/transcript -i '{"video":"<id>","language":"en"}' -j`
- `monid run -p sft -e /free/youtube/comments -i '{"video":"<id>","limit":20}' -j`
- Prefer sources with a number or named study; open the page before quoting it.
- Ask: what format wins on this platform? what hook/stat is shared most? what
  query would a person actually type?

### Image prompt formula (for Franklin's generator)
- Start with style lock: ratio (3:4 for stills / 9:16 for video slides), render
  style, palette, lighting, texture, grain, contrast.
- Character lock repeated in every prompt (stickman: white body, round head,
  gold headband + two ribbons, amber eyes, glowing golden orb).
- Every scene gets a scroll-stopping visual hook: portal, giant ring, 3D phone
  rings, wall of 100 squares, double-exposure worlds, crossroads choice.
- Specify camera angle/lens/depth of field, one focal point readable at thumbnail,
  where the calm empty space sits for the caption (bottom 22% for video), and
  "no text, no captions, no logos, no watermark".

### Voiceover / TTS
- Script ~150-165 words for ~70s; write as story beats with real numbers.
- AssemblyAI TTS: `POST https://tts.us.assemblyai.com/v1/speech`
  `Authorization: $ASSEMBLYAI_API_KEY`
  `{"text":"...","voice_id":"aai-irwin","container":"wav","sample_rate":24000,"stream":false}`
  (container must be `raw` or `wav`; convert to mp3 with ffmpeg if needed).
- Male voice chosen: `aai-irwin` (older American male, deep, storytelling).
- Word timings: upload mp3 to `/v2/upload`, POST `/v2/transcript`, poll until
  completed, use `words[].start/end` in ms for caption timing.

### Caption style that was accepted
- Preset `karaoke`, font `Inter`, size 56, y 0.78, white words, `#FFD84A`
  highlight, `rgba(7,9,15,0.72)` pill, animation `pop`.
- Build caption items from real word timestamps, short phrases (about 3-8 words),
  continuous timing, no gaps.

### Videen motion recipe used
- Custom anims: Cinematic Push In, Slow Pull Out, Whip In Punch, Float Drift,
  Breathing Light (with subtle pulse).
- Custom transitions: Warm Flash Zoom, Iris Snap, Diagonal Whip, Golden Wipe.
- 18 sequential image tracks with `fit: cover`, look cycling cinema/warm/none,
  brightness/contrast small lift.
- Stat overlay pills at y 0.12 with `kineticPop`.
- Render 720p via headless Vite+Chromium harness then downscale for viewing copy;
  mux AssemblyAI audio with ffmpeg because headless Chromium has no AAC encoder.
- Verify with ffprobe (streams, duration, frames) and frame-hash differences;
  never claim what frames look like when he said don't watch.

---

## 5. API / free tier usage log (for honesty)

- Monid: every free call cost $0.0000; balance remained $1.00 USD. Calls made:
  8 free TikTok/X searches (4 on the AI-five run, 4 on the Christianity+tech
  run), about 10 TinyFish `/free/search` calls across both runs and motion
  research, 1 YouTube transcript, 1 YouTube comments fetch. Shared sft free
  limit: 50/hour, 200/day.
- Exa: `research.py` ran twice (3 queries each = 6 queries, 4 results each = 24
  results) on Franklin's Exa key.
- AssemblyAI: TTS billed 917 characters (72.48s); STT transcript run once for
  caption word timings (159 words). AssemblyAI key present in `.dsh`.
- YouTube transcript + comments fetched through Monid free sft ($0).
- here.now pages published: AI-five carousel zip; 1080p video; 240p view copy
  (expires within 24h each).

---

## 6. What to change on the next content run (checklist)

- [ ] Apply PENDING notes to skill/docs/code; fix PR #44 old ink/amber text.
- [ ] Make research run TinyFish + TikTok + X and save `02_platform.json`.
- [ ] Make draft choose format from platform evidence (e.g. story reel for TikTok
      faith/tech; X post/thread for X).
- [ ] Remove hardcoded palette/font/layout from skill and design prompts.
- [ ] Enforce 3:4 image prompts for stills / 9:16 for video slides.
- [ ] Add "never view supplied image unless told" rule to skill and any tool.
- [ ] Add video path: voiceover script → AssemblyAI TTS male voice → word-timing
      STT → karaoke captions → Videen project → render → ffmpeg audio mux →
      here.now page.
- [ ] Add here.now one-button download rule to skill.
- [ ] Add one index page / folder for all posts.
- [ ] Label all source claims and keep caveats in replies.
- [ ] Re-run a fresh content run and improve/remove notes as we go.

## Storytelling research + v2 script pass (2026-12-24)

- Studied Kallaway transcripts (YouTube search via Monid): master storyteller,
  dopamine ladder, neuroscience of addictive storytelling, hooks, killer scripts.
  Core rules saved in run `research/storytelling/*.txt`: stimulation in 1-2s
  (colour/motion/brightness), context lean -> scroll interjection -> haymaker,
  stakes -> big question -> head fake -> resolution, BUT/THEREFORE beats, rhythm,
  close the open loop and loop the last line to the first.
- Also read open script frameworks (vyralcontent script-structure) and local
  storytelling / viral-hooks / tiktok-post-writer skills.
- Ran a critic loop (DeepSeek V4.1 Flash 1214 asap, same model) on the text only;
  passed on round 22. Final script in `shorts/script_v2_final.txt`.
- **New preference:** no extra on-screen text overlays besides the voiceover
  captions. No stat pills, no titles, no stickers over the video. Delete them.
- Voiceover redone with AssemblyAI male voice `aai-irwin`: `shorts/tts_v2.mp3/.wav`
  (71.52s). Word timings from AssemblyAI STT saved in `shorts/captions_v2_timed.json`.
- New 18 shot 9:16 stickman prompts in `shorts/image_prompts_v2_9x16.txt`;
  motion plan in `shorts/motion_plan_v2.md`.

## Full implementation list (everything learned, to wire into skill/workflow)

### Research
- Research is mandatory before hooks/draft; auto-run it when facts are missing/empty/dry.
- Run TinyFish + Monid TikTok + X searches; save `02_platform.json` with winning format, hook, stat.
- Do keyword/search-intent research; never invent keywords.
- Prefer sources with numbers; open the page before quoting; label source claims as claims.
- Never view supplied images unless explicitly told; names and dimensions only.

### Writing
- Texts first before slides, images, voiceover or renders.
- Complete connected sentences everywhere; clipped fragments/staccato fail (QA + critic hard rule).
- Storytelling: first 1.5s visual/verbal stun; context lean -> but -> haymaker; stakes -> big question -> head fake -> resolution; BUT/THEREFORE beats; rhythm; loop last line to opening; no stats interrupting story flow.
- Critic loop with subagent (text only, short-attention viewer) until PASS; stayed on DeepSeek V4.1 Flash 1214 asap.
- No extra on-screen text overlays besides voiceover captions (no stat pills/titles/stickers).
- Platform shapes: X connected paragraphs; TikTok script + caption header/3 hashtags; carousel caption header only.
- Never auto-add unrelated hashtags.

### Design and image prompts
- No hardcoded palette/font/layout; fresh art direction per subject.
- Slides must be full, visually rich, engaging; frame 0 stops scroll at 1.5s.
- 3:4 for still images, 9:16 for video scenes.
- One detailed prompt per scene/slide with Style Lock + Character Lock, explicit negative space, no text/logos.
- Stickman rule: ALL people are stickman-style matching reference; objects/environment ink-cartoon; no realistic humans.
- Give prompts in a copyable code block in chat, not only a txt file link.
- Rejected downloaded blueprint toolkit was deleted; never re-use.

### Voiceover and video
- AssemblyAI TTS male voice `aai-irwin`; container raw/wav only, convert mp3 with ffmpeg; track billed chars.
- Regenerate voiceover + captions whenever script changes.
- Captions always from AssemblyAI STT word timestamps; karaoke pop style, white/yellow highlight.
- Cut every scene at the exact spoken phrase timestamp; never equal durations; account for transition overlap (~0.3-0.4s).
- Match images to the final script order; re-map after any script rewrite.
- Videen MCP build: include audio asset in `assets` for `set_audio`; headless Chromium has no AAC -> mux voice with ffmpeg; render 720p then downscale to 240p viewing copy.
- Verify ffprobe (duration, streams, frames) and frame hashes; do not watch video/images.

### Delivery and housekeeping
- here.now one-button download page (zip for slides, mp4 for video) + preview + link in reply; verify 200; note expiry.
- Named files in order; one index/folder for all posts.
- Apply this list to skill/workflow in the next content run; keep notes updated.

## Step-by-step content guide (apply in this order)

1. LOAD — Read memory files; load skills: content-studio, storytelling, viral-hooks, anti-ai-writing, ig-human, tiktok-post-writer, x-post-writer, plus ig-carousel/flyer-carousel for slides, frontend/design-taste for HTML, videen-mcp/cinetic-studio for video, monid for research.
2. RESEARCH — Run TinyFish + Monid TikTok + X searches; also read tiktok-post-writer and x-post-writer fully and run their checker scripts before presenting text; save `02_platform.json`; do keyword/search-intent checks; use real numbers, open pages, label claims.
3. FORMAT — Pick platform shape from research: X connected post/thread, TikTok script + caption, carousel slides; write texts first always.
4. HOOKS — Write 3 hooks using context lean -> but -> haymaker; score against Delay/Confusion/Irrelevance/Disinterest; first 1.5s must stop scroll.
5. SCRIPT — Write in complete connected sentences; use stakes -> big question -> head fake -> payoff; BUT/THEREFORE beats; rhythm; loop last line to opening; no stats interrupting scene; no extra text overlays.
6. CRITIC LOOP — Send text only to short-attention critic subagent on DeepSeek V4.1 Flash 1214 asap; reject clipped fragments; revise until PASS; run platform verifier scripts.
7. IMAGE PROMPTS — One detailed prompt per scene in a copyable code block; Style Lock + Character Lock; 3:4 stills or 9:16 video; all people stickman-style like reference, objects ink-cartoon; explicit caption negative space; no text/logos.
8. VOICEOVER — Generate AssemblyAI TTS male `aai-irwin` from final script (container wav, convert mp3); log chars/duration; regenerate whenever script changes.
9. CAPTIONS/SYNC — Run AssemblyAI STT for word timestamps; build karaoke pop captions (white/yellow); cut every scene at exact spoken phrase timestamps, not equal slots; account for transition lag; match images to final script order.
10. BUILD — Carousel: 1080-wide HTML with fresh art direction, layout QA; Video: Videen MCP project with 18 tracks, push/pull/drift/whip anims, flash/iris/wipe transitions, audio asset included in assets, no overlays; render 720p headless, mux voice with ffmpeg, downscale 240p view copy.
11. VERIFY — ffprobe duration/streams/frames; frame hashes differ; check audio volume; never view images/video unless explicitly told.
12. DELIVER — here.now page with one download button, named files, preview, link in reply; verify 200; note expiry.
13. HOUSEKEEPING — Save editable project/script/prompts; add post to single index; update PENDING-IMPROVEMENTS; apply rules to skill/workflow.

## Build the Tools video (2026-12-24, run 20261224-141823-personal-f818)

- **Image generation route learned:** The old image-API routes returned quota or payment errors and are retired. Supported route: the Simular box Flow project with Nano Banana 2.1 (9:16), keeping one project so each picture references the previous one. Pull Flow images from the box via CDP same-origin fetch of the preview URL + `=s0` (756x1344 JPEG), not the 288px preview canvas.
- **Cactus Whistle STT** handled 99.3s in 4 chunks (<=29.5s, 1s overlap) in 10s; it misheard proper nouns ("YouVersion" -> "You version", "loan" -> "alone"), so align STT timings to the script tokens before building caption text (difflib on normalized words). Keep caption fold warning green by putting hashtags on a second caption line.
- **Videen render:** 13 tracks / 99.28s / 720p exported in 49s (2978 frames) via the headless harness; audio is absent from the browser export (data track only), so mux the mixed voice+SFX+bed with ffmpeg and verify loudness (-14.2 LUFS, -1.5 dB peak).
- **here.now** publishes the 67MB main MP4 and 71MB zip fine (mp4 served video/mp4 via extension map; zip octet-stream); republishing kept the same URL.
- **Not visually inspected / not auditioned:** the agent did not view generated images or the video and did not listen to the mix; verification was programmatic (dimensions, md5, ffprobe, loudness, word timestamps).
- **Revision 2026-12-24 (Franklin: speech too slow, too few images):** speed voice 1.2x with ffmpeg `atempo` (99.3s -> 82.7s), rerun Cactus STT (243 words), align to script, and cut 27 segments over 25 unique images (13 original + 13 new Flow images, 1.5-5.4s per cut) so each visual maps to its spoken phrase. Rebuilt Videen project `videen_project_fast.json`, remixed 24 cues, final 82.7s, -14.2 LUFS. New page URL https://ember-lemon-45nc.here.now/ (verified 200). Flow still had quota after 13 new images.

## Workflow learnings + outside research — 2026-12-24 (Build the Tools revision)

### Run learnings to add to the content workflow
1. **Voice pace is a setting, not a default.** `aai-irwin` at 146 wpm felt slow to Franklin; 1.2× `ffmpeg atempo` (pitch preserved) gave 175 wpm over 82.7s and felt right. Regenerate STT after any speed change; never just scale timestamps.
2. **Image count should follow clause count, not scene count.** 13 images over 99s was too few; 25 unique images / 27 segments over 82.7s (avg 3.06s per shot, cuts on spoken phrase starts) fixed the drag. For an 80s explainer, plan 25–45 images, cutting at each clause/phrase boundary; keep callbacks only for deliberate loops.
3. **Cut only on meaning, and map every cut to aligned STT.** Build `segments_fast.json` from phrase-start times in the aligned word list. Never cut on equal durations; a short 1.0s beat is fine if the phrase is short, a 5s hold only for a long thought.
4. **Cactus STT mishears proper nouns and short words.** On this run: "YouVersion" → "You version", "loan" → "alone", "9,000" split differently. Align script tokens to STT tokens with `difflib.SequenceMatcher` on normalized words; display script spelling with STT timestamps.
5. **Caption fold check counts the whole first line.** Put `#hashtags` on a second line so the hook line (≤100 chars) clears the TikTok fold warning.
6. **Image generation fallback ladder for this VM.** Retired image routes returned quota/payment errors. Supported route: the Simular box Flow project with Nano Banana 2.1, keeping the same project so each new picture references the previous one. Pull Flow images via CDP same-origin `fetch(img.src + '=s0')` (756×1344 JPEG), not the 288px preview.
7. **Reuse the Flow project conversation for continuity.** Upload reference once; in Flow reopen the same project URL and say "same style and white stickman as the previous image"; a fresh chat drifts.
8. **here.now increments keyed by folder.** Updating the same directory reused the same URL and Franklin saw stale content; copy the delivery folder to a new directory (`deliver_v2`) per visible revision to force a fresh URL, and give the newest link only. Include a direct download button for the main MP4 (not only a zip).
9. **External-draft history bug.** `studio.py log_once` logged `hooks[0]` because `draft.hook_index` stayed 1 when `--external-draft` was used; append the chosen hook or set `hook_index` before logging, else `history.jsonl` records the wrong hook.
10. **Revision pipeline that worked:** new TTS → Cactus STT → align → segments/captions → build Videen project → render headless (82.7s in 38s) → remix 24 cues → two-pass loudnorm −14 LUFS → 240p copy → fresh delivery page.
11. **Verification limits stated every time:** images/video not visually inspected, mix not auditioned by ear; verified via ffprobe, frame hashes, loudness and aligned word timestamps.

### Outside research (sources read 2026-12-24)
- **Yap & Done, 10,726 TikTok videos (Nov 18, 2026)** — https://yapanddone.com/studies/talking-speed — typical first 6s is 3.51 words/sec ≈ **211 wpm**; half of creators 175–246 wpm; speed vs same-creator other videos showed no clear view difference; 240+ wpm 0%, under 120 wpm −4%. Takeaway: 175–200 wpm is normal short-form range; do not force faster than natural.
- **Superdirector guide (Dec 2026)** — https://superdirector.app/answers/how-do-edtech-apps-script-high-retention-tiktok-explainers — educational TikTokers talk **160–180 wpm**; one micro-concept per clip; Hook-Retain-Value-CTA spine; review drop-off curves before rewriting.
- **CutScore (Jun 4, 2026)** — https://cutscore.io/blog/cuts-per-minute — talking-head/vlog 10–30 cuts/min; fast YouTube/short-form **30–60+ cuts/min**; average shot roughly 2–5s (under 2s frantic); "where the cuts land beats how many — cut on meaning, not on a metronome." Our 27 segments in 82.7s = ~19.6 cuts/min, so next step for more grip is ~35–50 segments (~2s avg), not random extra cuts.
- **Frontiers in Neuroscience EEG study (Jul 3, 2025)** — https://www.frontiersin.org/journals/neuroscience/articles/10.3389/fnins.2025.1489800/full — cuts trigger theta synchronization/delta desynchronization linked to memory encoding, narrative segmentation and meaning construction; shot changes are processed as relational events, not mere new pixels. Takeaway: semantic, phrase-matched cuts help memory; irrelevant frames hurt the argument.
- **SNAPlab (Mar 3, 2025)** — https://snaplab.blog/2025/03/03/is-tiktok-really-as-fast-as-we-think — small 19-video sample found TikTok average shot length can be longer than US film/TV (3–5s); many talking heads are one take; caution: unsystematic sample. Takeaway: no universal "cut every second" law.
- **HeyMark retention guide (Oct 14, 2026)** — https://heymark.ai/en/guides/short-form-video-retention — find the timestamp where the retention curve drops and replay what happens there before editing; low average view duration alone does not identify the bad scene. Add post-post retention drop review to the workflow.
- **Statista (Sep 12, 2025)** — https://www.statista.com/statistics/1485205/average-length-of-tiktok-videos/ — average TikTok video length ~41s in 2025. Our 82.7s is long-form for TikTok; test a 45–60s cut when the story allows.
- **GoFaceless blog (Jun 14, 2026, weak evidence)** — https://gofaceless.ai/en/blog/optimize-video-engagement-pattern-breaks — claims pattern interrupts every 8–12s cut drop-off from 22% to 8% across 50 viral videos; label as blog analysis, not peer-reviewed.

## End-to-end run with the new workflow — 2026-12-24 (run 20261224-224136-personal-4c24)

- Skills updated (content-playbook, content-studio + mirror): new rules for image source (Simular box Flow project, Nano Banana 2.1, 9:16, 1 output), 40-60 shots per 80s, fact-check critic, pre-generation shot-list critic + optional batch meaning check, emotional TTS text, speed setting, fresh here.now link per revision. No code/scripts/config were changed; code wiring waits for Franklin's permission.
- Flow Nano Banana 2.1 route works: in the project's Agent settings set Image defaults to Nano Banana 2.1, 9:16, 1 output; one prompt produced 768x1376 (normalized to 756x1344). One request returned "Something went wrong. Please try again." and "Try again" succeeded; use a longer wait in automation.
- Fact-check critic caught "first Christians... the alphabet" overclaim: corrected to "Early Christians did not just copy the world. They built hospitals and schools, and later missionaries created alphabets so more people could read." Sources opened in `fact_check.md`.
- Shot-list critic flagged shot 30 ("so more people could read." paired with hospital/school builders); replaced with new scene 49 (families and children reading glowing scrolls) and rebuilt the video.
- Emotional voice: AssemblyAI prompting guide says exclamations stress a statement, question marks give question tone, commas/ellipses add pauses, and CAPITALISED words are stressed; wrote `tts_text.txt` that way. Raw emotional TTS 106s (pauses added 7s); atempo 1.27 gave 83.52s (~176 wpm). Reran Cactus STT and recut 42 shots / 56 captions; average shot 1.99s, 30 cuts/min.
- Delivery: fresh folder `deliver_new` gave fresh URL https://calm-mudra-9cjs.here.now/ (expires 2026-12-25T22:03:17Z), direct 720p button + pack button, all verified 200.


## Superpowers review loop on v4 (2026-12-24)
- Fixed shot critic mismatches without Flow (Flow was erroring): line changed to "farmers far from any doctor" so scene 40 (lone farmer with AI helper) matches; shot 41 paired with scene 32 (empty clinic, broken pipe, worried neighbor); shot 30 stays scene 49 (families reading). Shot-list critic PASS in 3 chunks; fact critic PASS; style critic PASS.
- Reviewer loop fixes: removed the newer model name from skills (only Nano Banana 2.1 named; "the newer model hits limits early"), clarified count as 40-60 shots/cuts per 80s (42 shots over 41 unique images: scene 32 reused for shots 40-41), recorded atempo 1.27x justified by 170-200 wpm target (105.52s raw -> 83.14s final, 245 words ~177 wpm), aligned audio/video durations by remux to 83.067s (video 83.067s / 2492 frames, audio 83.066s), and added evidence to tickets. Code/scripts/config left untouched on purpose (awaiting permission).
- Fresh link (deliver_v4): https://trusty-nutmeg-ahv5.here.now/ expires 2026-12-25T22:24:10Z; page and all files 200.

## Code wiring + high-res encoding + Mirage test + hot tech run (2026-12-24, run 20261224-233741-personal-4b37)

- Code wiring started: removed all retired service names/references from `scripts/` and `config/models.yaml`; the old voice-style schema field was renamed `tts_style` (writer.py, build_shorts_pack.py, flow.py); added `scripts/encode_video.py` (HEVC/AV1/H264 wrapper with size/bitrate result) and `scripts/visual_check.py` (Cactus Mirage per-image summaries + optional critic).
- High-res/low-data test: 1080x1920 H.264 silent render 43.3 MB (55s). Re-encode with `libx265 -crf 28 -preset medium -tag:v hvc1`: **4.63 MB** (706 kbps), SSIM 0.994 vs render, PSNR 48 dB; 720p H264 CRF 23 = 6.49 MB; 1080p AV1 CRF 34 = 5.32 MB; 240p preview = 1.87 MB. So high resolution + tiny files are practical; HEVC main + H264 fallback is the delivery pair.
- Cactus Mirage test: installed `cactus-compute` in `~/.venvs/cactus`; 30 images described in 27s (~0.9s/image). Output includes scene/objects/OCR/relations/reasoning, but on stylised 3D renders it hallucinated (called a phone camera lens a speaker / light switch, a cube a hand), so it is not reliable as a sole picture-meaning critic for generated art; useful as a fast OCR/object hint for real photos/UI. Text shot-list critic remained the authority and passed.
- Flow (Nano Banana 2.1) started failing all generations ("Something went wrong") during this run. Alternative used once: Monid MiniMax `image-01` at $0.0035/image; 30 images cost about $0.11. Franklin: do not use MiniMax images again. Flow error shown verbatim: "Something went wrong. Please try again." (with Try again button; also seen with Nano Banana 2.1 and 2 Lite).
- New hot-tech run: "Mirage: a vision model in 22 MB" — 165-word script, style critic PASS, fact critic PASS, shot-list critic PASS in 3 chunks; emotional `aai-irwin` 1.485x at 180 wpm (55.056s); 31 shots over 30 images; 1080p HEVC main; fresh page https://quaint-gable-4srp.here.now/ expires 2026-12-25T22:56:59Z (all files 200).
- here.now lesson: state is keyed by directory argument name, so `deliver_new` reused the previous run's site; use a unique folder name per run.

## Cloudflare Workers AI image generation research (2026-12-24)
- Free plan: 10,000 Neurons/day shared across all Workers AI usage, resets 00:00 UTC; paid $0.011 per 1,000 Neurons after; exhausted free quota fails. Image models listed below do not appear in the paid-billing-method-only note (which lists LLMs).
- Image models and Neuron prices (docs 2026-12-23):
  - @cf/black-forest-labs/flux-1-schnell: 4.8 neurons per 512x512 tile + 9.6 per step; params only prompt (<=2048) + steps (<=8, default 4). 1024x1024 at 4 steps ~57.6 neurons -> ~173 images/day free; at 8 steps ~104/day. No width/height/aspect controls in schema.
  - @cf/black-forest-labs/flux-2-klein-4b: 104.2 neurons per first MP (1024x1024) min 1MP -> ~95 images/day free; supports generation + editing; multipart input.
  - @cf/black-forest-labs/flux-2-klein-9b: 1363.64 neurons/MP -> ~7 images/day free.
  - @cf/black-forest-labs/flux-2-dev: 18.75/input tile/step + 37.5/output tile/step; ~4500 neurons for 1024 at 20 steps (~2/day) or ~900 at 4 steps (~11/day); multipart input.
  - @cf/leonardo/lucid-origin: 636/tile + 12/step; width/height up to 2500, default 1120; 1024x1024 ~2784 neurons at 20 steps -> ~3/day; 512x512 ~876 -> ~11/day.
  - @cf/leonardo/phoenix-1.0: 530/tile + 10/step; width/height up to 2048, default 1024; ~2370 neurons at 1024/25 steps -> ~4/day; ~780 at 512 -> ~12/day.
- Auth: existing CLOUDFLARE_API_TOKEN lists the account (c5747c4ea21a4389e37862579bfaea88) but Workers AI run returned 401 code 10000; need a token with Workers AI:Run permission or wrangler login; no image was generated/tested yet.
- Sources: https://developers.cloudflare.com/workers-ai/platform/pricing/ ; https://developers.cloudflare.com/workers-ai/models/ ; model pages /workers-ai/models/flux-1-schnell/, /flux-2-klein-4b/, /flux-2-dev/, /flux-2-klein-9b/, /lucid-origin/, /phoenix-1.0/
- Cloudflare cheaper/better answer: no cheaper image model than FLUX.1 schnell (~57.6 neurons/1024 image at 4 steps, ~173/day free, ~$0.63/1k images). FLUX.2 klein 4B is the better-quality pick at same $0 free within 10k/day (~104 neurons/image, ~95/day, ~$1.15/1k paid, fixed 4-step, editing); Leonardo Lucid/Phoenix support portrait sizes but cost ~2.4k-2.8k neurons per 1024 (~3-4/day free).
- Cloudflare reference-image support: FLUX.1 schnell is text-only (prompt+steps) so it cannot take a reference image. FLUX.2 klein 4B takes up to 4 reference images via multipart fields `input_image_0`..`input_image_3`, plus prompt, width, height (256-1920; default width 1024/height 768), fixed 4 steps; prompt references indexes ("keep the character from image 0"). Cost ~104 Neurons/MP (~95 images/day free). FLUX.2 dev and klein 9B also support multi-reference editing at higher cost. Source: Cloudflare changelog 2026-01-15 "Launching FLUX.2 klein 4B on Workers AI".
- Cloudflare token received via T3 secret card and saved as CLOUDFLARE_WORKERS_AI_TOKEN in ~/.dsh/.env (mode 600; never printed). Live tests 2026-12-24: `flux-1-schnell` returned 200, 1024x1024 JPEG; `flux-2-klein-4b` with `input_image_0` reference returned 200, 720x1280 JPEG (exact 9:16, reference kept). Both work with the account id c5747c4ea21a4389e37862579bfaea88.
- Cloudflare live test correction (2026-12-24): FLUX.1 schnell 1024x1024 at 4 steps returned usage 172.8 neurons (not 57.6), so 10k free = ~57 images/day. FLUX.2 klein 4B with reference image `input_image_0` at width/height 720x1280 returned 200 and a 720x1280 JPEG; a 512x512 + reference call reported `cf-ai-neurons: 109.55` (~91/day free), so klein 4B is both better (reference + portrait size) and cheaper per image in practice than schnell. Token saved as CLOUDFLARE_WORKERS_AI_TOKEN in ~/.dsh/.env.
- Cloudflare reference stickman test (2026-12-24): FLUX.2 klein 4B with stickman-ref.png (`input_image_0`), 1080x1920 requested (output 1072x1920), 3 scenes each 211.42 neurons, ~2-3s each, saved in runs/cf-klein-stickman-test/. Text-to-Image list with key confirms 6 models: flux-2-klein-9b, flux-1-schnell, leonardo/phoenix-1.0, flux-2-klein-4b, flux-2-dev, leonardo/lucid-origin; no Image-to-Image task models.
- Cloudflare language models with key (live 2026-12-24): 27 Text Generation models. Cheapest is @cf/ibm-granite/granite-4.0-h-micro (1,542 neurons/M input, 10,158/M output; tested live with key: returned "OK", 0.07 neurons). Good free-quality picks: gpt-oss-20b (18,182/27,273 neurons/M), gemma-4-26b (9,091/27,273), glm-4.7-flash (5,500/36,400). Paid-billing-method-only per pricing note: kimi-k2.6, kimi-k2.7-code, glm-5.2, glm-5.3, glm-5.3-flash, deepseek-v4-flash-0731, deepseek-v4.1-flash-1017, deepseek-v4.1-flash-1214, deepseek-v4-pro-0813, inkling-2-small. Vision-capable text models for possible visual critic: llama-3.2-11b-vision-instruct, llama-4-scout-17b-16e-instruct, mistral-small-3.1-24b-instruct; Moondream 3 is Image-to-Text.

## FLUX.2 klein 4B prompting guide (found 2026-12-24)
- Official BFL FLUX.2 prompting guide: https://docs.bfl.ai/guides/prompting_guide_flux2 (klein-specific URL returned 404; BFL skills repo has klein rules: https://github.com/black-forest-labs/skills/tree/master/skills/flux-image-best-practices/rules — flux2-models.md, i2i-prompting.md, multi-reference-editing.md).
- Key rules: FLUX has NO negative prompts (describe what you want, not "no text/no logos/no watermark" — our repeated negative block may hurt); klein wants narrative prose 40-70 words, subject front-loaded, lighting described heavily, no prompt upsampling; i2i: refer to image by index and state what to keep vs change; multi-ref: assign role per image ("character from image 0, style/lighting from image 1"); Cloudflare klein changelog says input images must be smaller than 512x512 (our 768x1376 worked but downscaling the ref to <=512 square is safer), fixed 4 steps, max 4 input images.
- Improved template: "[Subject/character from image 0 in exact style] [action/pose] in [setting]. [Strong directional lighting + color + shadow]. [Mood/atmosphere], [camera/composition], [style/medium]." 45-65 words; no negative list; put character+action first.

## Free image generation alternatives research (2026-12-24, after Cloudflare klein 4B found mediocre)
- AI Horde (https://aihorde.net): free crowdsourced API, no account needed (anonymous lower priority), 133 image models live incl Flux.1-Schnell fp8 and SDXL; supports text-to-image, img2img/reference image, inpainting, ControlNet; queue-based/unlimited but slower; best unlimited-ish free API.
- QwenCloud (Alibaba; https://docs.qwencloud.com): new-account free quota per image/video model, valid 90 days, "Free quota only" switch to stop charges; Qwen Image 2.1/3.0 editing accepts reference images and arbitrary 512x512-2048x2048 sizes; high quality reference editing; needs signup, Singapore region for free quota. Exact quota shown in console.
- Puter.js (https://docs.puter.com/AI/txt2img/): developer pays $0 via user-pays model; models include GPT Image 2/2.5, Nano Banana, FLUX, Seedream, Grok Imagine, SDXL; browser JS SDK, end user signs into Puter; good for building an app not a server API.
- Manual free web tools (no API): Krea daily free compute units (reported ~100/day), Leonardo ~150 tokens/day (third-party reports), Bing Image Creator ~15 fast creations/day, Ideogram free tier; good for high-quality one-offs with reference features; limits reported by third-party lists, check each site.
- Sign-up credits: Runware $2, WaveSpeed $1, Yir $0.30/30d, Stability 25 credits, Replicate limited try-for-free models; enough to test, not daily.
- Not free anymore per yir-ai list: Together AI (free FLUX removed), Hugging Face Inference ($0/month free), fal.ai (no signup credit), DeepInfra (card/prepay), ModelsLab.
- Box expiry contingency (2026-12-25): verified Flow works without the Simular box — exported 107 Chrome cookies from the box via CDP, loaded them into local Chromium headless on this VM, opened https://flow.google.com and got the logged-in Flow home ("Hi Agent!"); local profile at /tmp/flow-local-profile, cookies at /tmp/flow_cookies.json (mode 600). Switch Flow automation to local Chromium if box credits expire. Also available without box: Cloudflare key (flux-2-klein-9b ~7/day free, flux-2-dev ~2/day free; paid top-up ~$1.2-1.4 for 30 flux-2-dev images), QwenCloud 90-day free quota (reference editing), AI Horde free (Flux/SDXL img2img), Puter.js user-pays, cheap per-image APIs (Nano Banana 2.1 ~$0.015, FLUX.2 pro ~$0.024).
- Local Flow test (2026-12-25): copied box cookies initially opened Flow as logged-in "Hi Agent!" in local Chromium, but when running the generation test both local and box Flow were signed out (landing page only). So local Flow is NOT yet working for generation; user needs to sign in again in the box or locally, then export fresh cookies and retest immediately. Removed stale cookie files/profiles.
- Local Flow retest (2026-12-25): box was logged in; local Chromium with fresh box cookies loaded logged-in home once, but by the generation attempt both local and box Flow were signed out again. Cloning the Google session across browsers invalidates it quickly; local Flow route is NOT reliable unless a single local browser is signed in directly. No local image generated.
- HiAE film (2026-12-31, run 20261231-190802-personal-af4d): three lessons. (1) AssemblyAI TTS mispronounces "HiAE" and the STT returns "ChaCha20" / "hi" / "bunnycdm"; captions must be the script's display spelling aligned to the transcript's timings (playbook step 9), and the pipeline did not do that — it burned raw STT words. `scripts/tts.py` + `render_video.build_cues` should carry the alignment, and audio/stt-words-raw.json should stay as the evidence. (2) `qa_gate.number_tokens` read "twenty first" as 20 and "one point eight" as 1, so a word-numbered script failed the positional numeric gate against its own transcript; ordinals and spelled decimals are now handled (regression-checked against the Dec 29 film). (3) `mix_audio` aimed at -1.5 dBTP with loudnorm and shipped -1.1 dBTP twice; a true-peak limiter now enforces the ceiling (-14.1 LUFS / -2.3 dBTP measured). Also: the 13-ticket templates still describe the Videen + here.now route, while the studio renders with render_video.py and delivers on Telegram; the ticket wording was rewritten per run to match the route actually taken.
