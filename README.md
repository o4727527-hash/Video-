# 🎬 Video Factory

Automated YouTube video generator — history, crime, world events & mysteries.

**Pipeline:** GitHub Actions → LLM → Rendering → GitHub Release → Make.com → YouTube

## Quick Start

1. Clone: `git clone https://github.com/o4727527-hash/Video-.git`
2. Copy `.env.example` → `.env` and fill in keys
3. `pip install -r requirements-factory.txt`
4. Test locally: `DRY_RUN=true python scripts/main_long.py`
5. Push and enable Actions

## Required Secrets

Add to **Settings → Secrets → Actions**:

| Secret | Where |
|---|---|
| `OPENROUTER_API_KEY` | openrouter.ai |
| `GROQ_API_KEY` | console.groq.com |
| `GH_MODELS_TOKEN` | GitHub → Settings → Developer |
| `MAKE_WEBHOOK_URL` | make.com scenario |
| `NOTIFY_EMAIL` | your email |
| `GMAIL_APP_PASSWORD` | myaccount.google.com/apppasswords |
| `GH_PAT` | GitHub PAT (for committing outputs) |

## Variables

| Variable | Default |
|---|---|
| `DRY_RUN` | `true` |
| `MUSIC_VOLUME` | `0.30` |
| `VIDEO_LONG_BITRATE` | `6M` |
| `VIDEO_REELS_BITRATE` | `8M` |

## Status

- ✅ Batch 1: Foundation
- ✅ Batch 2: Script Engine (Outline + Script + SQLite)
- ✅ Batch 3: Rendering (Music, Voiceover, Mix, Thumbnails, Subtitles, Scenes)
- ✅ Batch 4: Upload (GitHub Release + Make.com + Email Notifications)
- ✅ Batch 5: Polish (Reels workflow, Tests, Weekly Analytics, Docs)

## Project Layout

```
video-factory-full/
├── .github/workflows/      # long-video, reels, weekly-analytics, notify
├── scripts/               # pipeline stages 1–6 + utils
├── config/                 # config.yml + LLM prompts
├── assets/                # soundfonts, fonts, logo (manually placed binaries)
├── tests/                  # pytest suite (pure logic, mocked external calls)
├── docs/                   # setup, architecture, troubleshooting
├── output/  data/  reports/
└── topics.md  factory_used_topics.json
```

## License

MIT — see `LICENSE`.
