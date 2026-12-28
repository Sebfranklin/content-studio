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
| Cloudflare worker `content-cron` | unchanged: it calls the bot's public `/cron?slot=leads` URL, which did not move |
| `~/.agents/skills/content-studio/SKILL.md` | symlink now resolves into `content-studio/skill/SKILL.md` |
| `~/.dsh/skills/trixel-leads/SKILL.md` | rewritten to the new paths |

**Two schedulers, one job:** the Cloudflare worker and the local crontab both
trigger the lead run. The crontab line exists because the worker's trigger has
not fired since 2026-12-22. Both are still live, and the lead pipeline's
lockfile is what stops a double run. Do not remove either without deciding
which one is the real trigger.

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
| `paths-alive.sh` (crontab, units, skill files) | `RESULT paths-alive: 26 paths checked, 0 missing` |
| secrets in either new repo | `git grep -nE "sk-|thk_live|ghp_|xoxb-"` returns nothing |
