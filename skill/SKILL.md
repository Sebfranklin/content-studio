---
name: content-studio
description: Use when Franklin wants to create, research, write, check, render, drop or mark posted social content for his personal account or TrixelTech, including when a posting-time reminder arrives. Content work runs in T3 Code; Telegram is notification-only.
---

# Content studio

Work in `/data/home/workflow/content`. Use one helper: `python3 scripts/studio.py ...`.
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
