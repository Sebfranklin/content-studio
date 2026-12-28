# Split of `workflow` into `trixel-leads` and `content-studio` — 2026-12-28

One git repo held two jobs: finding and drafting outreach to business leads, and
producing social content. This note records what moved, what stayed, and how to
undo any part of it. The old repo is untouched and still runs.

## The rollback point

| What | Value |
|---|---|
| baseline tag in `workflow` | `pre-split-2026-12-28` |
| master commit behind it | `43481fb` |
| live commit the split was cut from | `0cb6936` (`feat/design-diagram-critic`, 31 ahead of master) |

The split was cut from the live commit, not from master, because the working
tree carried uncommitted lead changes and those are what actually ran. Each new
repo's first commit is the real history of its folder (`git subtree split`), the
second is a sync with the live working tree.

## Where the seam is

The lead code needs three things from the content side: the model caller
(`writer.py`), the route resolver (`router.py`) and the one settings file that
names the model (`config/models.yaml`). They stay in `content-studio`.

`trixel-leads/paths.py` is the only file that names a directory:

| Variable | Default | Holds |
|---|---|---|
| `TRIXEL_DATA` | `/data/home/trixel-data` | `leads_master.csv`, `prospect_history.csv`, `runs/`, `site_cache/`, `state/` |
| `CONTENT_ROOT` | `/data/home/content-studio` | `scripts/writer.py`, `config/models.yaml`, `tracks/trixel_catalog.json` |

Before: six absolute paths to the content tree were spelled out across the lead
code. Now there is one seam and one place to edit.

The service catalogue (`trixel_catalog.json`) is **read** from `content-studio`,
not copied, so a service added once is offered by both. The message gate
(`check_msgs.py`), the WhatsApp link builder (`wa.py`) and the site audit
(`audit.py`) were **copied** into `trixel-leads/lib/` because they are lead-only
code; the old copies stay in `workflow/scripts/` and retire with the old repo.

## Data lives outside both repos

| Data | Real location | Old path (now a symlink) |
|---|---|---|
| lead master + history + runs + site cache + bot state | `/data/home/trixel-data/` | `workflow/trixeltech/leads/{leads_master.csv,runs,site_cache}`, `workflow/content/state/{leads_ui.json,leads_seen_updates.jsonl,active_session.json,bot.log}` |
| content renders (1.7 GB, never in git) | `/data/home/content-data/runs` | `workflow/content/runs`, `content-studio/runs` |

Every symlink points at one real file, so there is never a second writer.

**The rule that comes with a symlink:** code that writes one of these files
atomically must resolve the link first. `os.replace(tmp, link)` replaces the
*link*, not the file behind it, and the master then exists twice and drifts.
`lead_common.py` and `lead_analyze.py` in the old repo call `.resolve()` for
exactly this reason (found by the critic on 2026-12-28 and fixed the same day).

## Known coupling left on purpose

- **Two `bot_lib.py` copies.** The leads bot carries its own (in `telegram/`);
  content-studio keeps the original for `flow.py`, `intent.py` and `ui.py`.
  They are identical today apart from the state directory, and they will drift
  unless one is retired.
- **`scripts/scan_builds.py`** holds a hardcoded list of repo paths. That is a
  registry, not a data path, but it is the one runtime dict that names folders.
- **`tracks/trixel_catalog.json`** keeps a `source` string pointing at the
  original Word document inside the old repo. Provenance only; nothing reads it.

## What moved, and what stayed

**Moved into `trixel-leads`:** the seven lead scripts, `prospect_history.py`,
the message gate / WhatsApp builder / site audit, and the whole Telegram front
end (`bot_server.py`, `leads_bot.py`, `bot_lib.py`, `state_lib.py`) plus its
unit file. The `/leads` bot was living in the content tree and is leads work.

**Moved into `content-studio`:** everything else under `content/` — studio,
writer, router, models, tracks, worker, the content bot, the skill file — with
every `/data/home/workflow/content` path rewritten to `/data/home/content-studio`
and the Trixel brand logo copied in so a render never reaches into another repo.

**Stayed in `workflow`, on purpose:** `trixeltech/prospects`, `previews`,
`brand`, `research`, `social`, the film projects, `rules/`, `broadcast/`, and
the shared `scripts/` (db, notify, research, sync, checks). Lead *work* moved;
the client archive and the reference docs it cites did not.

## The outside world, re-pointed

| Consumer | Now points at |
|---|---|
| crontab, six content reminders | `/data/home/content-studio/scripts/studio.py`, log in `content-studio/state/` |
| crontab, Mon/Wed 07:00 lead run | `cd /data/home/trixel-leads && … lead_run.py`, log in `/data/home/trixel-data/runs/` |
| `content-bot.service` | `/data/home/trixel-leads/telegram/bot_server.py` (restarted, healthy on :4321) |
| `content-workflow-bot.service` | `/data/home/content-studio/scripts/content_bot.py` (restarted, healthy on :8791) |
| `content-agent-bridge.service` | `/data/home/content-studio/scripts/agent_bridge.py` |
| Cloudflare worker `content-cron` | its target URL did not move, so no re-point was needed; `worker.js` was still edited to accept the deployed daily trigger and to throw on an unknown one |
| `~/.agents/skills/content-studio/SKILL.md` | symlink now resolves into `content-studio/skill/SKILL.md` |
| `~/.dsh/skills/trixel-leads/SKILL.md` | rewritten to the new paths |

**Two schedulers, one job, and they do NOT overlap:** the Cloudflare worker
`content-cron` fires at 06:00 UTC and the local crontab line at 07:00 UTC on
Mon/Wed. An hour apart means the lockfile cannot help — it stops two runs that
overlap, not two in sequence.

The deployed worker trigger is **daily**, not the `0 6 * * 1,3` written in
`worker/worker.js`: the bot's own log shows `POST /cron?slot=leads` at 06:00 on
2026-12-22 (a Tuesday) and again on 2026-12-27 (a Sunday), each followed by
`leads run launched source=cron`. So the pipeline runs every day from the
worker, and the crontab used to add a second full 200-target run with drafts on
Mon/Wed.

**What changed instead of deleting one:** the once-a-day guard now lives in
`lead_run.py`, not in the crontab line. Three things launch that script — the
crontab, the bot's `/cron?slot=leads` endpoint and the `/leads` button — and a
guard in the cron line only ever covered one of them. Now all three pass
through it:

- `runs/<today>/state.json` has `finished_at` → refuse, exit 0, print
  `skipped: already ran today` (the cron line greps for that and stays quiet
  instead of pinging).
- `state.json` exists without `finished_at` → the morning run crashed, so it
  continues that run rather than losing the day.
- `--force` runs anyway.

`worker.js` accepts both the Mon/Wed and the daily trigger string, because
`wrangler.toml` says one thing and the deployment does another, and it throws on
a string it does not know — a silent no-op is how the drift went unnoticed.

**Still Franklin's call:** whether the worker should be redeployed to the
Mon/Wed schedule in `wrangler.toml`, or left daily. Nothing here removes a
scheduler.

## What is still live in the old repo

`/data/home/workflow` still holds the whole tree, still passes its own checks,
and still has the symlinks it needs. It is safe to retire once these are true:

1. The two PRs are merged and both new repos are the copy Franklin works in.
2. `workflow/scripts/sync/sync-dropbox.sh` and the lead skill have been read
   once more; the sync script reaches the master through a symlink today.
3. Nothing in `workflow/trixeltech/` (prospects, previews, research, social) is
   still wanted by the lead pipeline. The lead code no longer reads it except
   `seed_master.py`, which only reads the old databases to import them.

Until then, deleting the old tree deletes: the client archive, the brand notes,
the film projects, the shared scripts, and the symlinks that keep old paths
working.

## Rollback, as copy-paste

```bash
# the old repo is already whole: nothing to restore, it never lost a file.
# Do NOT run `git checkout .` in workflow while the split is live: it would put
# leads_master.csv back as a real file beside the one in /data/home/trixel-data,
# which is two masters. Restore a single file by name instead:
cd /data/home/workflow && git checkout -- <one/path>
# a re-pointed unit
cp /data/home/.cache/split/units-backup/content-bot.service ~/.config/systemd/user/
systemctl --user daemon-reload && systemctl --user restart content-bot.service
# the old crontab
crontab /data/home/.cache/split/crontab-2026-12-28.txt
# the data, if a symlink is ever wrong
# real files live in /data/home/trixel-data and /data/home/content-data/runs
```

## What two fresh-context reviews found, and what was fixed

Review round 1 used the superpowers `requesting-code-review` template over the
four repo ranges. Its findings and their fixes, so the next reader does not
rediscover them:

| Finding | Fix |
|---|---|
| The lead run ran twice on Mon/Wed; the note's lockfile reasoning was wrong (the runs are an hour apart, not overlapping) | crontab line now skips when today's run already started; note corrected |
| The note claimed the worker had not fired since 2026-12-22; the bot log shows it firing on the 27th, and the deployed trigger is daily | note corrected with the log lines; `worker.js` now throws on an unknown trigger instead of returning `[]` |
| The leads bot's helper copy resolved `tracks/`, `schedule.yaml` and `runs/<day>-prep/` against the leads repo, where they do not exist | `telegram/state_lib.py` reads them through `CONTENT_ROOT` |
| `writer.py` appended the task row after its own chain, so the last fallback retried route 1 | the row is appended only when it is not already in the ladder |
| `PAIN_BRIEF` pointed into the data directory, where the file is not | points at `data/PAIN-BRIEF.md`, where it is tracked |
| `ensure_data_dirs()` was defined and never called | called at the top of `lead_run.main()` and `lead_analyze.main()` |
| The old tree's uncommitted files are the only record of what runs there | stated here: the old copies of the bot files are the shim the task asked for. Measured 2026-12-28: `git -C /data/home/workflow status --porcelain \| wc -l` → 167 lines, 28 of them under `trixeltech/leads/` or `content/`; only 3 are this migration's (the master symlink, the `content/.gitignore` line, and the `os.replace` fix, which is committed). The rest is Franklin's working tree and must be committed before that tree is retired |

Round 2 checked those fixes and found three more, all fixed:

| Finding | Fix |
|---|---|
| The crontab skip treated any `state.json` as success, so a crashed morning run would have cost the day its only run | the guard moved into `lead_run.py` and reads `finished_at`: finished → skip, crashed → continue |
| The guard existed only in cron; the `/cron` endpoint and the `/leads` button launched unguarded | one guard in `lead_run.py`, which all three callers run through |
| `wrangler.toml` says Mon/Wed while the deployment fires daily, so throwing on an unknown trigger would have failed five days in seven | `worker.js` accepts both strings and throws only on a genuinely unknown one |
| The note's secrets row matched itself, because the token it greps for appeared in its own text, so the documented command could never pass | the token is written with a character class (`thk_liv` + `[e]`) so the row cannot match itself |
| The note said "unchanged" about the worker while also describing changing it; the old tree's file count was quoted from memory | both corrected with measured numbers |

Round 3 added the stage timestamps and exposed three more, fixed here:

| Finding | Fix |
|---|---|
| `_parse_last_json` compared a per-object offset across different start points, so it ranked by length: a long earlier summary beat the short skip JSON, and the card reported a finished run that never started | the offset is made absolute (`start + end`) before comparing |
| The "already ran today → 200" branch was unreachable: `/cron` returns before the run, so a skip never reached that frame | `launch_run` now refuses synchronously when today's run finished, and the endpoint answers 200 for a refusal |
| A refusal was detected by the substring "already", so a real failure such as "lock already held" answered 200 | the test names the two refusal keys exactly |
| `analysis_failed_at` / `analysis_finished_at` were written and never read | the resume message now says which stage died |
| The checker read two of the four skill files, and the `.dsh` copy of the content skill still pointed into the pre-split tree | both skill directories are read, and that symlink was re-pointed |

A note on symlinks, since it bit twice: writing to a path that is a symlink
follows it and overwrites the file behind it (the `os.replace` bug above is the
same mechanism), so a skill file that is a symlink must be edited at its target.

Round 4 found one Critical and it was mine: `handle_cron` rebuilt the launcher's
answer with only `ok/slot/started/error`, so the `skipped`/`already_active` keys
never reached the test that reads them. Every "already ran today" still answered
502 and Cloudflare retried a job that had done the right thing. Fixed:

| Finding | Fix |
|---|---|
| `handle_cron` dropped the refusal keys, so the 200 path was dead code | the launcher's answer is passed through, not rebuilt; `POST /cron?slot=leads` on a finished day now answers `200 {"ok": true, "ran": false, "result": {"skipped": "already ran today"}}` |
| The reply body said `ok: false` with a 200 | `ok` now means "handled", `ran` means "a run started", so body and status agree |
| A cron refusal pinged the phone with "Tap Resume" | only a tap gets a reply; a cron refusal just logs |
| The log-tail skip branch was unreachable once the refusal became synchronous | removed |
| The checker skipped a missing skill file silently, and nothing ran it | it reports `MISSING <file> (skill file)`, and a daily cron line runs it at 08:10 UTC and pings only on failure |

Round 5 left two refusal branches still pinging the phone on a cron trigger, and
four smaller things. All fixed:

| Finding | Fix |
|---|---|
| Only the "already ran today" refusal was quiet on cron; the lock and busy-thread refusals still pinged, and a lock collision is the likeliest cron refusal | all three refusals check `source` before messaging; a cron refusal only logs |
| Tapping Resume after a finished run launched a thread that `lead_run.py` refused, so the card said "finished · 0/20 new" | the finished check applies to Resume too; nothing to resume is said plainly |
| The checker's `exit 2` could never fire (the skill loop always counted four files) | removed: two outcomes, 0 or 1 |
| The checker never read the Cloudflare worker, the one re-pointed scheduler a path check could not see | `worker/wrangler.toml` and `worker/worker.js` are checked like skill files; the deployed URL is a secret and the header says so |
| `handle_cron`'s unknown-slot return was unreachable | it raises instead, as a hard stop |
| The crontab notified "Leads run finished" on a lock collision, because the grep looked for `"skipped"` | it now notifies only on `"ok": true` |

Round 6's fixes left four holes, all closed:

| Finding | Fix |
|---|---|
| The crontab said "Leads run finished" when the analysis stage failed, because it grepped for `"ok": true` from a summary printed *before* the analysis | `lead_run.py` prints one final line `{"run": "done", ...}` only when the whole run finished, and the cron line greps for that |
| `handle_cron`'s unknown-slot raise was unreachable behind a duplicate 400 in the HTTP layer | the HTTP layer now calls `handle_cron` first and maps its `ValueError` to 400, so the slot list has one owner |
| The checker read the worker's files but never their coupling, and `wrangler.toml` and `worker.js` disagree today | it extracts every cron string from `wrangler.toml` and requires a matching `SCHEDULE` key in `worker.js` |
| A `Run 20 Test` showed no progress at all, because the update step was a fixed 40 rows | the step is a quarter of the target, 5 to 40 |

Round 7's fixes held, with four loose ends, all closed:

| Finding | Fix |
|---|---|
| The fixed `bot_server.py` was on disk but the listener was older, so every live `/cron` answer still came from the pre-fix body | the service was restarted; `POST /cron?slot=content` now answers `400 {"error": "unknown slot 'content'"}` and `/cron?slot=leads` answers `200 {"ok": true, "ran": false}` |
| The trigger check was comment-blind: it searched the whole of `worker.js`, so a cron string in a comment passed | it reads only the keys inside the `const SCHEDULE = { … }` block |
| Only toml → js was compared, so the extra trigger `worker.js` accepts was invisible | both directions are compared: unknown deployed trigger = MISSING, accepted-but-not-deployed = NOTE |
| `backup_and_clean.py`'s docstring and `scan_builds.py`'s repo list still named `/data/home/workflow` | the docstring follows the repo; the list says why the pre-split repo is still scanned |

Round 8 found one real bug behind a docstring:

| Finding | Fix |
|---|---|
| `backup_and_clean.py` and `build_shorts_pack.py` computed `WORK_TMP` with two `dirname()`s, which after the split landed on `/data/home/tmp` instead of the repo: the cleanup uploaded nothing and cleaned nothing, and render leftovers piled up | both use `ROOT/tmp`, so it follows the repo. Proved: both now resolve `/data/home/content-studio/tmp` |
| `scan_builds.py`'s comment said the pre-split repo was "listed first"; it is the fifth key | the comment says what is true |
| The trigger check cannot see the deployed trigger at all (it lives in Cloudflare) | the header now says so, and the NOTE is that drift made visible instead of a silent pass |

Round 9's review found that the two-dirname bug had two more homes:

| Finding | Fix |
|---|---|
| `render_carousel.py` and `ui.py` computed `tmp` as `/data/home/tmp`, so carousel working files and the Chrome profile landed outside the repo and "Clean tmp" could not see them | both use `ROOT/tmp`. `history.py` and `research.py` were checked and their two-dirname ROOT is correct (they want the repo root) |

Round 10's review found one class of stale reference the path check could not see:

| Finding | Fix |
|---|---|
| The trixel-leads skill still named repo-relative paths (`workflow/trixeltech/OUTREACH.md`, `content/config/models.yaml`, `trixeltech/leads/prospect_history.csv`). From the new leads repo those mean `/data/home/trixel-leads/...`, where nothing exists, yet the path check passed because it only matched `/data/home/...` | the skill now names absolute paths, and the check flags any bare `workflow/`, `content/` or `trixeltech/` path inside a skill file as MISSING |
| `ui.py`'s `_clean_tmp()` used `ROOT` from a star import that sits below the module's own `ImportError` guard, so it would NameError if ever revived | it computes the path from `__file__` |
| 3.5 MB of render leftovers sit in `/data/home/workflow/tmp`, which neither repo's cleanup reaches any more | left in place: the old tree is Franklin's to retire, and deleting is his call |
| The note said the old repo shows 167 status lines; it shows 168 | the number is a measurement, not a promise; the note's row already says the tree must be committed before it retires |
| The trigger check header said the deployed trigger cannot be read "from here"; `wrangler` is installed, it just needs network + auth | header corrected to say what is true |

Round 10b's review found the guard itself was untracked:

| Finding | Fix |
|---|---|
| The crontab ran `paths-alive.sh` from the live `your-setup` branch, where the file was untracked — a checkout would delete it and the daily guard would die silently, exactly like `ping-watch.mjs` did | committed on the live branch (`57d9753`, synced to `f37363d`), identical to PR #58 |
| The relative-path regex missed `~/workflow/...` and `./content/...` | rewritten with a look-behind so it catches the bare form and both spellings, and never flags an absolute path. Probed: appending both forms to the skill printed four MISSING lines and exited 1 |
| `ui.py`'s comment said two `dirname()`s put the path on `/data/home`; from `scripts/ui.py` they put it on the repo root | comment corrected |

Round 11 found the split's single-writer rule broken once more, in the old tree:

| Finding | Fix |
|---|---|
| `workflow/trixeltech/leads/prospect_history.py` still wrote beside itself, where `leads_master.csv` is a symlink and `prospect_history.csv` does not exist: one `add` from the old tree forked the history | it now resolves both to `/data/home/trixel-data`, honouring `TRIXEL_DATA` and `LEAD_HISTORY_PATH`. Proved from the old tree: both paths exist in trixel-data |
| The relative-path check still let `$HOME/workflow/…` and `../workflow/…` through | the regex accepts those prefixes too and strips trailing punctuation. Probed: four MISSING lines for two spellings |
| `ui.py`'s comment implied `tmp/` exists at the repo root; it is created by a render, so a fresh checkout frees 0 | comment says so |

Round 12's review found two blind spots in the checker and three small
divergences in the old tree:

| Finding | Fix |
|---|---|
| The checker only matched absolute `/data/home/...`, so a cron line spelling `$HOME/...` or `~/...` was invisible | it expands those spellings before extracting paths. Probed: two ghost cron lines printed MISSING and 2 missing |
| Every path under `.venvs/` was skipped, so a deleted venv or a mistyped interpreter in cron went unnoticed | the interpreter is checked; only the secret `.env` files are skipped. 42 paths checked |
| The old tree's `seed_master.py` pointed `OUT_DEFAULT` at the symlink, `lead_run.py` did not create `trixel-data`, and `prospect_history.py` ignored `TRIXEL_HOME` | all three now match `trixel-leads`: resolved path, directory creation, same env-var lookup |
| The trigger check reads the two files, not the deployed worker | stated in the header; the NOTE is the visible form of that gap |

Round 13's review found two more gaps in the checker and two in the old tree:

| Finding | Fix |
|---|---|
| The checker expanded `$HOME/` and `~/` but not `${HOME}/`, and counted the interpreter twice when cron already named it | `${HOME}/` is expanded now and the interpreter is appended only when the scan missed it; 41 paths checked, one interpreter line |
| The old tree's `lead_common.py` hardcoded `/data/home/trixel-data`, so with `TRIXEL_DATA` or `TRIXEL_HOME` set it and `trixel-leads` wrote different files | it reads the same env seam as `paths.py`; proved both ways |
| `seed_master.py`'s docstring still promised the old path | says the resolved path |

Round 1 could not run the acceptance dry runs (read-only budget); those were run
by hand and their output is in the table below.

## Proof it works (run 2026-12-28, 09:30-09:45 UTC)

| Check | Result |
|---|---|
| `lead_run.py --target 3 --dry-run` in the new repo | `dry_run: true`, `master_rows: 4157`, same 5 planned sources |
| `lead_run.py --target 2 --analyze --with-drafts` | 2 new leads, `drafts_pass: 2`, `errors: []`, master now 4159 rows |
| `lead_analyze.py --dry-run --limit 1` | task `leads`, model `deepseek-v4.1-flash:free`, base URL and 4-link chain read from `models.yaml` |
| the house gate on every draft | 51 of 51 pass `lib/check_msgs.py` |
| `studio.py --help` and `studio.py remind personal 1 --dry-run` | same commands, same reminder, nothing sent |
| `curl 127.0.0.1:4321/health` after the restart | `{"ok": true}`; the `/leads` card still builds all six buttons from 4157 rows |
| `curl 127.0.0.1:8791/health` | content bot live from the new path |
| `paths-alive.sh` (crontab, units, skill files) | `RESULT paths-alive: 26 paths checked, 0 missing`. The script is in your-setup PR #58 and not on the live branch yet, so run it from the branch: `git -C ~/your-setup show fix/paths-alive:scripts/checks/paths-alive.sh \| bash` |
| secrets in either new repo | `git -C <repo> grep -nE "(sk-[A-Za-z0-9]{20,}\|thk_liv[e]\|ghp_[A-Za-z0-9]{20,}\|xoxb-[0-9])"` exits 1 in both. The character class in `thk_liv[e]` is deliberate: a plain literal makes this very row match itself. The loose pattern `sk-\|ghp_\|xoxb-` also hits PNG bytes and the word "mask-image", so it proves nothing. |
