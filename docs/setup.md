# Setup Guide — Video Factory

This guide takes the repository from a fresh clone to a production schedule that
publishes a long video (and a short reel) every day at 18:00 America/New_York.

## 1. Prerequisites

- Python 3.11+
- `ffmpeg` installed on the machine (GitHub-hosted runners install it in CI)
- `fluidsynth` + a GM soundfont for generated music (see §6; a silent fallback
  kicks in when they are missing)
- A public GitHub repository (free Actions minutes for public repos)
- Free API keys: OpenRouter, Groq, and a GitHub Models token

## 2. Clone and prepare the environment

```bash
git clone https://github.com/o4727527-hash/Video-.git
cd Video-

python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements-factory.txt
```

## 3. Environment file

```bash
cp .env.example .env
```

Open `.env` and fill in the keys. `.env` is gitignored and must never be
committed.

| Variable | Purpose |
|---|---|
| `OPENROUTER_API_KEY` | Primary LLM provider (OpenRouter free model) |
| `GROQ_API_KEY` | Fallback provider #1 (Groq free tier) |
| `GH_MODELS_TOKEN` | Fallback provider #2 (GitHub Models gpt-4o-mini) |
| `GH_PAT` | GitHub PAT used to commit outputs and create Releases |
| `MAKE_WEBHOOK_URL` | Make.com scenario webhook that receives the video payload |
| `NOTIFY_EMAIL` | Mailbox that receives success/failure emails |
| `GMAIL_APP_PASSWORD` | Gmail App Password for SMTP STARTTLS |
| `DRY_RUN` | `true` = generate locally only; `false` = publish |
| `MUSIC_VOLUME` | Music gain relative to voice (default `0.30`) |
| `VIDEO_LONG_BITRATE` | Long video bitrate (default `6M`) |
| `VIDEO_REELS_BITRATE` | Reel bitrate (default `8M`) |

## 4. GitHub repository secrets and variables

In the repository, open **Settings → Secrets and variables → Actions**.

### Secrets ( → Secrets → New repository secret)

| Secret | Where to get it |
|---|---|
| `OPENROUTER_API_KEY` | https://openrouter.ai/keys |
| `GROQ_API_KEY` | https://console.groq.com/keys |
| `GH_MODELS_TOKEN` | GitHub PAT with `models:read` |
| `GH_PAT` | GitHub PAT with `repo` and `workflow` scopes |
| `MAKE_WEBHOOK_URL` | URL of the Make.com webhook trigger |
| `NOTIFY_EMAIL` | Your Gmail address |
| `GMAIL_APP_PASSWORD` | https://myaccount.google.com/apppasswords (2FA must be on) |

### Variables ( → Variables → New repository variable)

| Variable | Default |
|---|---|
| `DRY_RUN` | `true` (flip to `false` only after testing) |
| `MUSIC_VOLUME` | `0.30` |
| `VIDEO_LONG_BITRATE` | `6M` |
| `VIDEO_REELS_BITRATE` | `8M` |

## 5. Local dry-run test

```bash
export DRY_RUN=true
python scripts/main_long.py
```

Expected result: `output/YYYY-MM-DD/topic.json` and `run.json` written, logs in
`logs/`, no upload performed. Run `python scripts/main_reels.py` to exercise the
vertical pipeline the same way.

Run the test suite before pushing:

```bash
pytest -q
```

## 6. Manual binary assets (gitignored)

These files are not committed (see `.gitignore`) and must be placed manually:

| Path | Source |
|---|---|
| `assets/soundfonts/FluidR3_GM.sf2` | FluidR3_GM soundfont (musical-artifacts.com mirrors) |
| `assets/fonts/BebasNeue-Regular.ttf` | Google Fonts — Bebas Neue |
| `assets/fonts/Oswald-Regular.ttf` | Google Fonts — Oswald (fallback) |
| `assets/logo.png` | Channel logo; a dark 80×80 placeholder ships in the repo |

If the soundfont or `fluidsynth` binary is missing, the music stage logs a
warning and produces a silent track instead of failing the run. If a font file
is missing, the thumbnail overlay falls back to DejaVu Sans Bold, then to the
Pillow default font.

## 7. Enable the workflows

1. Push the default branch as `main`.
2. In the **Actions** tab, enable GitHub Actions for the repository.
3. Open **Long Video Factory → Run workflow** to trigger a manual dry run.
4. Inspect `output/` and the `logs-*` artifact after the run completes.

## 8. Flip to production

1. Set repository variable `DRY_RUN` to `false`.
2. The hourly cron gate publishes only at 18:00 America/New_York; manual
   `workflow_dispatch` runs regardless of the hour.
3. Long videos time out at 60 minutes; reels at 30 minutes.

## 9. Make.com webhook and YouTube upload

The code never uploads to YouTube directly. After the GitHub Release is created,
Stage 6 POSTs a JSON payload (title, description, category, tags, thumbnail path,
video asset URL, SRT path) to `MAKE_WEBHOOK_URL`.

Recommended Make.com scenario:

1. **Webhook** trigger receiving the payload.
2. **GitHub** module — fetch the release asset URL.
3. **YouTube** module (OAuth connection) — create upload:
   - Title and description from payload; credits line appended.
   - Category mapping: `history`→`People & Blogs`, `crime`/`mysteries`→`People & Blogs`, `world_events`→`News & Politics`.
   - Visibility: `private` first, then `public` after review (recommended).
4. **Gmail** module optional send-out on success.
5. Error route → returns HTTP non-2xx so Stage 6 logs the failure (it does not
   abort the pipeline).

## 10. First-run checklist

- [ ] `pytest -q` passes locally
- [ ] `DRY_RUN=true python scripts/main_long.py` writes `run.json` with status `success`
- [ ] All seven secrets exist in GitHub
- [ ] Soundfont and fonts present under `assets/`
- [ ] Make.com webhook returns 200 for a test payload
- [ ] Manual workflow dispatch succeeds with `DRY_RUN=true`
- [ ] `DRY_RUN` flipped to `false` only after all of the above
