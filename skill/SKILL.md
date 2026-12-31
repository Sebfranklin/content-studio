---
name: content-studio
description: Use when Franklin wants to create, research, write, check, render, drop or mark posted social content for his personal account or TrixelTech, including when a posting-time reminder arrives. Content work runs in T3 Code; Telegram is notification-only.
---

# Content studio

Work in `/data/home/content-studio`. Use one helper: `python3 scripts/studio.py ...`.
Telegram is notification-only: it sends posting-time reminders and short replies, it does not carry work. Content work happens in T3 Code via `studio.py`. There are no buttons, sessions or shared brief files.

## Flow

1. **Find the slot.** If a reminder or Franklin names the track/slot, read `schedule.yaml` and `tracks/<track>.yaml` for the pillar and voice. If it is not named, ask one short line: "Personal or Trixel, and which slot?" (or pick the next due slot from `tracks/*.yaml`).
2. **Get the idea.** If Franklin gives an idea, use it. If he asks for ideas or replies with `1`, `2` or `3` after a reminder, run:
   ```bash
   python3 scripts/studio.py suggest TRACK SLOT
   ```
   Show the 3 saved angles in one short message (use `--refresh` only when he asks for new ideas). If he picks a number, use that suggestion as the idea; if not, ask which one or take his own idea.
3. **Create the run.**
   ```bash
   python3 scripts/studio.py new --track personal --slot 1 --idea "..." --format single_card
   ```
   Formats: `single_card`, `carousel`, `x_post`, `x_thread`, `short_video`.
   Default `single_card`; ask only if the format changes the work.
4. **Research first — required for any topic post.** News, facts, quotes, comparisons, "5 things" lists and any new topic all need it:
   ```bash
   python3 scripts/studio.py research RUN_ID
   ```
   `hooks` now auto-runs research when `02_facts.json` is missing, empty or dry-run, and refuses to continue with zero sources. Never write a dry-run facts file by hand. Show only 2-3 useful findings with their links. If `errors` is present, say research failed; never say sources are verified.
   - Real numbers beat opinions: prefer sources with a stat, a named study or a concrete time/cost change (e.g. "4 hours to 3 minutes"). Search snippets are a lead, open the page before quoting its number.
   - Check what is already working on the target platform before writing hooks: Monid free search is $0 — `monid run -p tinyfish -e /free/search` for the web, `-p sft -e /free/tiktok/search` (sortBy most-liked, postedWithin last-3-months) and `-p sft -e /free/x/search`. Use what top posts actually promise, not invented keyword tags.
   - Never invent search keywords in hooks. If a keyword list is shown, it must come from the research step or be marked as a guess.
5. **Write 3 hooks.**
   ```bash
   python3 scripts/studio.py hooks RUN_ID
   ```
   Show the 3 hooks in one short message. Let Franklin pick one, ask for new ones (`--note "..."`), or edit one.
6. **Write the draft.**
   ```bash
   python3 scripts/studio.py draft RUN_ID --hook N
   ```
   Add `--note "softer tone"` when Franklin asked for a change.
   If it exits with duplicate blocked, explain it and ask for a different hook.
   QA must pass. If QA fails, show the failure lines and fix or redraft; never approve a failed draft.
7. **Review.** Show the draft in the chat in a few lines (headline/slides, script or tweets).
   - Approve: go to step 8.
   - Edit: `draft RUN_ID --hook N --note "change..."`.
   - Drop: `python3 scripts/studio.py drop RUN_ID`.
8. **Render after approval.**
   ```bash
   python3 scripts/studio.py render RUN_ID
   ```
   Show the returned PNG paths as images in chat (`![slide](/abs/path.png)`) and the captions/tweets. The helper logs approved after a successful render.
9. **Mark posted.** When Franklin says posted:
   ```bash
   python3 scripts/studio.py posted RUN_ID
   ```
   Report the history log and backup result.

## Reminders

Posting-time alerts come from cron using `studio.py remind TRACK SLOT`. Each reminder already carries 3 suggested angles and saves them in `state/suggestions.json`. When one arrives on Telegram, Franklin picks `1`, `2`, `3` or his own idea in T3 Code; use `studio.py suggest TRACK SLOT` to read the saved angles and continue at step 3 with the chosen idea.

## Writing skills to load before writing

- For every format: `anti-ai-writing` and `ig-human`.
- Hooks and covers: `viral-hooks`.
- Carousels: `ig-carousel` (image-led design at the ratio from the brief/draft, dynamic slide count from the story, subtle consistent handle when appropriate, detailed image prompt with anchors for every slide) and `flyer-carousel` for the art-direction/storyboard gate.
- X only: `x-post-writer`. TikTok/video: `tiktok-post-writer`.
- Design/HTML slides: `design-taste-frontend` + the `DESIGN_SYSTEM` in `scripts/design_html.py`.
- Never write clipped fragments or taglines. Every slide, caption and post uses complete connected sentences that explain the thought and flow into the next line.
- Carousel captions are header only (the hook line, plus 3 hashtags on TikTok). Do not summarise the slides in the caption; the caption's job is to make people open the slides.

## Image prompts, slides and delivery (proven in the Dec 2026 AI-five carousel)

- Write image prompts BEFORE rendering, one per slide, and hand them to Franklin first so he can generate while the slide HTML is built.
- Every prompt states the ratio from the brief/draft (for example 4:5 at 1080x1350, 3:4 at 1080x1440, 9:16 at 1080x1920 or 16:9 at 1920x1080), one consistent visual world across the deck, the style from the brief, "no text, no logos", and where the empty negative space sits for the headline.
- Slide HTML canvas and ratio follow the brief/draft (for example 1080x1350 at 4:5 or 1080x1440 at 3:4), with fresh art direction per subject: choose palette, fonts, composition and whether to use numbers per slide from the topic and brief. Never force ink/amber, Bebas Neue, a stat on every slide or a fixed `NN / 07` counter; carry branding subtly and vary composition across slides.
- Put generated images in `runs/<id>/input/x-01.jpg` ... and reference them as full-bleed `.photo` background layers with a `.veil` for text contrast.
- Render with `studio.py render RUN_ID --ratio <ratio from brief> --external-design runs/<id>/x-carousel.html`; layout QA must pass all slides before delivery.
- Delivery pack: export high-quality JPEGs named in order (`AI-5-Things-01-Cover.jpg`), zip them as `AI-5-Things-Carousel-TheFranklinSeb.zip`, put them on one here.now page with a single download button and a preview grid, then verify page + zip return 200. Never hand over loose files one by one.
- Do not claim what an image looks like unless someone viewed it; say "not visually checked" when only programmatic QA ran.

## Hard rules

- Never call the old Telegram content flow, bot server, worker or button state.
- Never render without a passed `05_qa.json`; `studio.py render` enforces this.
- Complete connected sentences everywhere; clipped fragments fail QA.
- Animated HTML deliverables always include the real GIF file beside them and a visible Download GIF button on the page.
- Carousel slides need a detailed image prompt (10+ words) and a canvas ratio from the brief/draft; any ratio in design_html.RATIO_DIMS is valid.
- Keep replies short and plain. One fact per line. No closing offers.
- Do not touch lead-gen files or the shared `content-bot` service.


## One layout, one render command (2026-12-29)

- A run has one canonical layout: `08_caption.md`, `09_plan.md`, `shots.json`, `audio/vo-final.mp3`, `audio/stt-words.json`, `scenes/scenes.json`, `out/`. `python3 scripts/studio.py normalize RUN_ID` imports an older layout (39e4-style `shots-pre.json`, 0217-style `shorts/`) without deleting anything; a second, different copy is refused, not guessed.
- `studio.py new` resumes the open run when the idea matches one, and stops with a list when several match. `--resume RUN_ID` is the exact path. `studio.py status RUN_ID` prints the stage, the 13 ticket states and anything still missing.
- The film is one command: `python3 scripts/render_video.py RUN_ID` builds captions from the word timings, renders each scene with its own camera move, mixes voice with licensed music/SFX when they are in `audio/music` and `audio/sfx`, encodes HEVC under 25 MB through `encode_video.py`, and writes `out/index.html` only after the file passes its checks. `--validate-only` answers "would this run render?" without rendering.
- Ticket files are receipts: a validated stage marks its ticket DONE with the artefact that proved it; a failure marks it BLOCKED and never DONE. The critic line stays PENDING REVIEW until a reviewer writes it.

## Workbook and tickets live in content-playbook

The workbook is the `content-playbook` skill at `~/.agents/skills/content-playbook/SKILL.md`.
Its tickets live in `~/.agents/skills/content-playbook/tickets/` and its helper is `~/.agents/skills/content-playbook/scripts/tickets.py`.
Load that skill and work its tickets 00–12 for every run.

## Full playbook (load this too)
For the complete current rules — storytelling/critic loop, platform checkers, Cactus Whistle STT, synced scene cuts, Videen rendering, sound design, here.now delivery — load the `content-playbook` skill (`~/.agents/skills/content-playbook/SKILL.md`).

## Video sound pass
- Videos get timed SFX plus one quiet ambient/music bed unless Franklin says voice-only.
- Derive cues from final script word timestamps; never hardcode sound IDs or one music track.
- Use free sources (Mixkit direct WAV/MP3, or the Cinetic sfx catalogue), record licence beside each file, mix with ffmpeg adelay/amix, verify levels; state if not auditioned by ear.
- Republishing here.now can create a new URL; always verify and return the newest link.

## New video workflow (Dec 2026, from the Build the Tools run)

- Picture count follows the spoken phrase: one picture per short spoken idea, about 40-60 shots/cuts per 80 seconds (1-2 seconds each). Cut on meaning, never on equal timers or irrelevant filler.
- Before generating pictures, the critic reads the shot list once (spoken line <-> picture prompt) and flags any mismatch; after pictures exist, one batch meaning check with an image-reading model when available, regenerate only flagged shots.
- Fact-check critic before script lock: every historical, biblical and statistical claim needs a named source; overclaims are rewritten to what the source says.
- Picture source: **Google Flow is the default** — `google-flow` skill, local headed Chromium/CDP on `Xvnc :2` with profile `/data/home/.config/chromium-aistudio`, never `--headless=new`, Nano Banana 2.1 (the newer model hits limits early; stay on 2.1); upload the stickman reference once, stay in the same project so each new image references the previous one, save full-size images into `runs/<id>/input/`. **No picture API is called for a normal post.**
- Picture source, on demand only: when Franklin asks for it *and* the brief carries `--image "<brief>"`, `studio.py render` generates the picture through Cloudflare Workers AI (`cloudflare_image.py`, default `@cf/black-forest-labs/flux-1-schnell`, ~1024 px JPEG in about a second). Never pass `--image` for a standing deck: it spends image credits.
- Voice: `aai-irwin` at lively natural pace; if slow, 1.2x with ffmpeg `atempo`; adjust (1.27x was used after emotional pauses) to land about 170-200 wpm and record the wpm. Add emotion through TTS text punctuation and CAPITALISED stress words (AssemblyAI prompting guide), keep normal case in the display script/captions. Rerun STT and recut after any voice/speed change.
- Captions: align STT timings to script spelling; hashtags on a second line so the hook line clears the 100-char fold.
- Delivery: each visible revision goes to a fresh folder/new here.now URL, page has a direct MP4 download button plus pack and preview; verify 200 and state 24h expiry.
- Code wiring stays untouched until the skill rules pass an end-to-end run and Franklin permits it.

### Image route fallback + code helpers (Dec 2026)
- Primary image route: `google-flow` (Flow is the default picture route; Cloudflare Workers AI only when a brief passes `--image`), Nano Banana 2.1, 9:16, 1 output. Antigravity was removed on 2026-12-27: its model lane never worked on this install (text-only models) and the binary stays only for the profile. If Nano Banana 3 does not work (`Something went wrong`, quota, error card), switch to Nano Banana 2.1 immediately (Franklin, 2026-12-27; P-46). If Nano Banana 2.1 itself returns "Something went wrong", try once later; if still down, stop and ask Franklin for the route. Do NOT use MiniMax for images again (Franklin, 2026-12-24). Monid's Nano Banana 2.1 endpoint is ~$0.034 at 1K if Franklin permits.
- High-resolution low-data encode: use `scripts/encode_video.py --video render.mp4 --audio mix.wav --out main.mp4 --codec hevc --crf 28 --preset medium`. Measured: 55s 1080x1920 HEVC CRF 28 = 4.6 MB at SSIM 0.994 vs the H.264 render; H.264 720p fallback 6.5 MB; AV1 CRF 34 5.3 MB. **Changed 2026-12-31, Franklin:** deliver ONE file only — the 1080p HEVC. No H.264 fallback and no 240p preview; the H.264 render is an intermediate, never a second deliverable. Only make a fallback file if a named platform rejects HEVC, and say which one asked. **Approval cleans up:** once Franklin approves the delivered video, the intermediates and any previous version of that film are deleted — the approved HEVC is the only file the run keeps. Deletion is Franklin's approval-triggered, not automatic.
- Visual inspection: `scripts/visual_check.py --run-id RUN_ID` runs Cactus Mirage locally (~0.9s/image) into `shorts/visual_report.md`. Mirage reads real photos/UI/OCR reasonably but hallucinates on stylised 3D renders (called a phone lens a speaker), so treat it as a hint only; the text shot-list critic stays the authority unless a human or stronger vision model verifies.
- here.now state is keyed by the directory argument (relative name such as `deliver_new`), so a second run using the same folder name overwrites the first site. Use a unique folder name per run (for example `mirage-4b37`).

## Two ways to run it (any model, any harness)

The studio is a sequence of **decided steps**. Nothing about a model or a vendor lives in the code: `scripts/studio.py` writes nothing itself when you supply the thinking, and it never learns which model you are.

**Lane 1 — a driving agent writes, studio.py enforces (no provider needed).**

```bash
python3 scripts/studio.py new --track personal --slot 2 --idea "..." --format carousel
python3 scripts/research.py --run-id RUN --external-facts facts.json     # rows you gathered
python3 scripts/studio.py hooks  RUN --external-hooks hooks.json         # your 3 hooks
python3 scripts/studio.py draft  RUN --external-draft draft.json --no-llm
python3 scripts/studio.py render RUN --external-design design.html
```

`facts.json` is `[{title,url,snippet,date}]`; `hooks.json` is `[{hook,label,why,keywords,facts:[{claim,url,date}]}]` (a citation whose URL is not in `02_facts.json` is dropped); `draft.json` is the same schema the writer returns; `design.html` must have one `<div class="slide">` per slide (the renderer reads `<div>`, not `<section>`). `--no-llm` makes QA report failures instead of asking a model to fix them. A run is provably model-free when `runs/RUN/usage.json` is absent.

**Lane 2 — a model writes through the router (change a YAML row, no Python edit).**

```bash
python3 scripts/studio.py new --track personal --slot 1 --idea "..." --model tokenharbor/mimo-v2.6-flash:free
python3 scripts/studio.py hooks RUN           # uses brief.json model, else config/models.yaml
```

`config/models.yaml` holds the ladder: `default`/`tasks` per job, and named provider blocks (`tokenharbor`, `sail`). `--model provider/name` or `--model name` wins for that run and is recorded in `brief.json`.

**Research is a ladder, not a vendor.** `config/models.yaml` → `tasks.research.providers: "tinyfish,exa"` (or `RESEARCH_PROVIDERS=exa`). `tinyfish` is free through `monid run -p tinyfish -e /free/search` (150 URLs/min, 1000/day, $0/call); `--fetch N` adds page text from `/free/fetch` (body field `-i '{"urls":[...]}'`, not `--query`); `exa` is the paid second. All providers return `{title,url,snippet,date}`, so QA and the fact checker never learn a vendor name.

**Never hand-build the slides.** The gates are real: duplicate check on the hook, QA on the draft, render QA on the PNGs, and the history log marks `approved` only after a successful render.
