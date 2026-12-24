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
