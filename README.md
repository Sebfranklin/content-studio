# content-studio

Making social content: scripts, research, drafts, renders, captions and the
scheduler that reminds you to post. Split out of `Sebfranklin/workflow` on
2026-12-28. See `MIGRATION-2026-12-28.md`.

## Where things live

| What | Path |
|---|---|
| this repo | `/data/home/content-studio` |
| renders (`runs/`) | `/data/home/content-data/runs` (symlinked in, never in git) |
| the model config | `config/models.yaml` |

## Run it

```bash
cd /data/home/content-studio
python3 scripts/studio.py --help
python3 scripts/studio.py new --track personal --slot 1 --idea "..."
```

The content bot is `scripts/content_bot.py` (`deploy/content-workflow-bot.service`).
The leads Telegram bot used to live here; it now lives in `Sebfranklin/trixel-leads`.
