# Studio pipeline — professional-grade improvements (list only, nothing started)

Based on everything built/tested in this thread, the standing preferences, and outside research.
Priority order: P0 = biggest quality gains now, P1 = next, P2 = polish/ops.

## P0 — Picture quality and meaning
- [ ] **Generate native 1080×1920+ images, not 720p upscales.** Flow gave 768×1376; Cloudflare klein-4b asked 1080 gave 1072×1920; MiniMax gave 720×1280. Source quality caps the render. Prefer a 2K source and let Videen downscale, or add a proper upscale/enhance step.
- [ ] **Use the BFL prompting guide for every image prompt:** no negative-prompt lists; 40–70 words of narrative prose; subject/action first; heavy lighting description; role per reference image ("character from image 0, lighting from image 1"); describe the reference image with a vision model first (we found the orange headband/tail and orange-glow eyes only that way).
- [ ] **Keep one character description locked across all scenes** (same exact words) and keep the same reference image; avoid generating from vague "white stickman" text alone.
- [ ] **Shot-list meaning critic before generation** (done in run 4c24): every spoken line next to its picture prompt; fix mismatches before spending image credits.
- [ ] **Picture-meaning check after generation** with a vision model (Cloudflare `mistral-small-3.1` worked for describing the reference; Mistral/Llama-4/Moondream are available with the key). Cactus Mirage was fast but hallucinated on stylised renders — use it only as a hint/OCR tool.
- [ ] **Picture count follows spoken phrases:** 40–60 shots/cuts per 80s (1.5–2.5s average), no consecutive duplicate images, callbacks only for deliberate loops.

## P0 — Edit polish
- [ ] **Move captions into the real safe zone:** current y=0.78 puts text on the bottom 22% edge; research says keep key text above bottom 420px (22%) on 1080×1920, inside roughly y 250–1410px, avoid right ~120px, 56–72px bold with outline, max ~42 chars/line.
- [ ] **Vary motion on every shot:** anchored micro-FX (glow pulse at lens, rings around phone, sparks at pump, ribbons of light) plus camera push/pull/drift; transitions chosen by meaning (iris, diagonal whip, golden wipe), never generic particles everywhere.
- [ ] **Beat/emphasis sync:** cut on spoken phrase starts (done) and accent major turns with a light whoosh/impact; add a stronger music lift/drop at the act change.
- [ ] **Pattern change every ~3–4s:** new image, new motion, or caption emphasis; research claims sub-second hooks and 3–4s pattern resets keep retention; our current 1.5–3s cuts fit.

## P0 — Voice and sound
- [ ] **Voice naturalness check:** target 170–200 wpm (Yap & Done measured ~211 wpm typical TikTok); keep emotional TTS punctuation (questions, exclamations, ellipses, CAPS stress); when atempo hits 1.45–1.5× it can sound rushed — test a slower option or different voice/emotion take and pick by ear.
- [ ] **Sound design pass with actual audition:** music-led licensed bed, timed SFX from words (not just scene starts), duck music under voice, master to −14 LUFS / −1.5 dB peak; currently mixes are verified by loudness only, not listened to.
- [ ] **Add a clean audio QA step:** check no clipping, no sudden level jumps, music not masking voice; note that no one has audited the mix by ear.

## P1 — Encoding and delivery
- [ ] **Always render 1080p, then encode HEVC CRF 28** (measured: 55s 1080p = 4.63 MB, SSIM 0.994, PSNR 48 dB) + 720p H.264 fallback (6.5 MB) + 240p preview (1.87 MB); `scripts/encode_video.py` does this.
- [ ] Verify `-movflags +faststart`, bt709 colour, 30 fps, AAC 48 kHz stereo; extract frames and compare hashes.
- [ ] **Fresh here.now folder with a unique name each revision** (relative folder name is the state key; `deliver_new` overwrote an earlier site). Direct 720p/1080p button + pack button; verify 200 and state expiry.

## P1 — Pipeline automation and reliability
- [ ] **One command runs the whole pipeline** (run → research → fact-check → script critic → shot list → image route → TTS → STT align → segments/captions → Videen project → render → audio mix → encode → page). Today several steps live in `/tmp` scripts.
- [ ] Wire the new rules into code (partly done: `encode_video.py`, `visual_check.py`, old service names removed); add a persistent image-provider router with explicit fallbacks and a recorded cost per run.
- [ ] **Stop depending on the Simular box for Flow:** box credits may expire and copied Google cookies get invalidated; either keep one persistent local browser signed in directly (one browser only) or use an API provider. Never clone the same Google session across two browsers.
- [ ] Make critic/ticket checks automatic before publishing; keep fact sources, prompts, shot list, captions and licences in the run folder; commit skill/rule updates via PR.

## P1 — Content and packaging
- [ ] **Hook and first frame tested as a pair:** 3 hooks, pick by short-attention critic; first frame readable muted; cover/thumbnail frame designed at the start.
- [ ] **Fact-check gate stays:** every historical/biblical/number claim matched to an opened source; label source claims; fix overclaims (we caught "Christians created the alphabet" and "farmers who cannot reach one").
- [ ] **Cut caption/prompt language to fifth-grade plain English**; complete connected sentences (already enforced), one core idea per video, payoff answers the hook and loops.
- [ ] **Post-publish retention loop:** read the retention curve, find the exact drop second, fix that beat in the next video; A/B hook/caption; log performance per post.
- [ ] Keep the single posts index and history row accurate (log the real chosen hook, not hooks[0]).

## P2 — Brand, research, and ops
- [ ] Per-track art direction/brand kit (palette, type, motion language, caption style) so the account looks consistent without repeating the same layout; avoid template/AI-slop cues.
- [ ] Research cadence: platform search (Monid/TinyFish) for hooks and formats, plus one technical read per month (retention, pacing, prompting, encoding); record sources.
- [ ] Asset hygiene: store reference images, prompts, outputs, licences; keep versions; clean stale temp files (disk is tight).
- [ ] Optional: local/open-source image models on GPU if available; cheap paid quality APIs (~$0.015–0.03/image) only when the video needs better than free routes.

## Research sources used
- CutScore cuts/min ranges (2026-06-04): https://cutscore.io/blog/cuts-per-minute
- Yap & Done 10,726 TikTok talking-speed study (2026-11-18): https://yapanddone.com/studies/talking-speed
- Frontiers EEG editing-cut study (2025-07-03): https://www.frontiersin.org/journals/neuroscience/articles/10.3389/fnins.2025.1489800/full
- BFL FLUX.2 prompting guide: https://docs.bfl.ai/guides/prompting_guide_flux2 ; BFL skills repo: https://github.com/black-forest-labs/skills/tree/master/skills/flux-image-best-practices/rules
- Cloudflare Workers AI pricing: https://developers.cloudflare.com/workers-ai/platform/pricing/
- 1080×1920 caption safe zones (2026-12-13): https://dev.to/amit_tripathi_6dfab6fde49/1080x1920-safe-zones-for-youtube-shorts-reels-and-tiktok-exact-pixels-pixel-loss-math-and-fof ; https://kreateflo.com/blog/safe-caption-placement-for-1080x1920-vertical-videos-1
- HeyMark retention guide (2026-10-14): https://heymark.ai/en/guides/short-form-video-retention/
- Short-form editing pacing sources: https://mkscreatives.com/blog/short-form-video-editing-retention ; https://luciecreatives.in/insights/short-form-video-editing-framework-viral-reels
