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
4. **Research only when needed.** For news, facts, quotes or a new topic:
   ```bash
   python3 scripts/studio.py research RUN_ID
   ```
   Then show only 2-3 useful findings with their links. If `errors` is present, say research failed; never say sources are verified.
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
- Carousels: `ig-carousel` (3:4 image-led design, numbered slides, handle on every slide, detailed image prompt for every slide).
- X only: `x-post-writer`. TikTok/video: `tiktok-post-writer`.
- Never write clipped fragments or taglines. Every slide, caption and post uses complete connected sentences that explain the thought and flow into the next line.
- Carousel captions are header only (the hook line, plus 3 hashtags on TikTok). Do not summarise the slides in the caption; the caption's job is to make people open the slides.

## Hard rules

- Never call the old Telegram content flow, bot server, worker or button state.
- Never render without a passed `05_qa.json`; `studio.py render` enforces this.
- Complete connected sentences everywhere; clipped fragments fail QA.
- Animated HTML deliverables always include the real GIF file beside them and a visible Download GIF button on the page.
- Carousel slides need a detailed image prompt (10+ words) and 3:4 design.
- Keep replies short and plain. One fact per line. No closing offers.
- Do not touch lead-gen files or the shared `content-bot` service.
