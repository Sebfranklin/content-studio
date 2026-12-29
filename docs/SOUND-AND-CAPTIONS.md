# Sound, captions and the voice — how a video is made now

Written 2026-12-29 after the first video to run the whole pipeline end to end. Read this before
touching `mix_sound.py`, `sound_design.py`, `sfx_fetch.py`, `tts.py` or the caption code in
`render_video.py`.

## The four commands, in order

```bash
# 1. voice + word timings (AssemblyAI), writes audio/vo-final.mp3 and audio/stt-words.json
python3 scripts/tts.py <run_id> [--speed 1.2]

# 2. grow the licensed effect catalogue and rewrite the readable list
python3 scripts/sfx_fetch.py --roles all --per-role 6

# 3. choose cues and the music bed, writing audio/…/cues.json and bed.licence.json
python3 scripts/sound_design.py <run_id>

# 4. mix: each effect levelled against the voice under it, then master to −14 LUFS
python3 scripts/mix_sound.py <run_id> --video <film.mp4> --out final \
        --cue-relative 1 --music-gain-db -6 --glue 1
```

`render_video.py <run_id>` then builds the captions, renders each shot, and refuses to ship a
film whose measured loudness or peak is out of bounds.

## What each piece decides

**The voice** (`tts.py`) — AssemblyAI speech with `aai-irwin`, then the same audio transcribed for
word timings. The wpm target is 170–200; below it, re-run with `--speed 1.2` rather than shipping a
slow read. The words file must carry `"timing": "seconds"` — `run_layout` reads a file it cannot
date as milliseconds and divides anything past 60 s by 1000, which collapses every caption.

**The captions** (`render_video.py`) — one ASS event per word, the spoken word in `#FFD84A`
(`&H4AD8FF`). Timing is the STT word boundary, never an estimate.

**The catalogue** (`audio/sfx-catalogue/`) — every effect is a licensed Mixkit file with a
`.licence.json` beside it, and `CATALOGUE.md` is generated from `catalogue.json`. Adding a sound is
a fetch, never a code edit; a file with no licence record is silently skipped by the mixer.

**The cues** (`sound_design.py`) — two lanes. The spoken line first, then the shot's visual
description and its image prompt. One cue per shot, precedence `impact → whoosh → paper → key →
click.soft → pop`, and every cue stores the literal phrase that matched plus which lane fired. A
shot that shows no trigger gets no cue; a run with fewer than 8 cues halts rather than filling with
filler. The music bed is chosen least-recently-used from `audio/music-catalogue/bed-rotation.json`
so two videos do not share a track.

**The levels** (`mix_sound.py`) — with `--cue-relative 1`, each effect is measured against the voice
RMS in a 0.8 s window centred on the cue and set 5 dB above it, capped at −6 dBFS on the effect
stem; an unvoiced window gets a fixed −20 dBFS and is marked `"reference": "unvoiced"`. `--glue 1`
runs a gentle compressor over the whole mix so many cues do not cost loudness by raising peaks.
Without `--glue`, a 24-cue mix lands at about −15.5 LUFS and fails the gate.

## Traps that already cost a session

- **AAC overshoot.** The master can sit at −2.8 dBTP and still measure +1.3 dBFS after encoding.
  Limit at the mux (`alimiter=limit=0.5…0.72`) and measure the delivered file, not the wav.
- **Re-limiting compounds.** Mux each variant from a video-only base (`ffmpeg -an -c:v copy`), not
  from a file that already has limited audio.
- **Pictures for video come from Flow.** Cloudflare Workers AI (`cloudflare_image.py`) is the
  on-demand route for a single picture on a brief; it is not the video route and using it for a
  film is a deviation, not a default. Nano Banana 2.1, 9:16, style lock, scenes named `scene_NN`.
- **The mix is still applied after the render.** `render_video.py` will encode a voice-only master
  and refuse it at −25 LUFS. Until the mix stage is wired inside the render, run step 4 and mux the
  soundtrack in.

## Proof to keep with a delivery

Loudness and true peak measured on the shipped file, cue count with each cue's `lane` and `why`, and
for a Flow film the project URL plus the ZIP hash. A receipt that only says "it rendered" is not
evidence.
