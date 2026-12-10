# Vynix Factory

Fully free, code-based daily video factory running on GitHub Actions:

- **Long video** — 1920×1080, 30 fps, H.264 6 Mbps, AAC 192k, ~600 s → YouTube
- **Reels** — 1080×1920, 30 fps, H.264 8 Mbps, AAC 192k, ~80 s → YouTube Shorts
- Both are gated to **6:00 PM America/New_York** and dispatched to YouTube through a Zapier webhook.

Everything stays in the approved stack: Python 3.11, Gemini (configurable model chain in `config/config.yml`), edge-tts, MoviePy, Pillow, NumPy, matplotlib only as a dependency placeholder. No paid APIs, no database, no banned libraries.

### Gemini model chain

`config/config.yml → llm` holds the chain; no code edit is needed to change models:

```yaml
primary_model: "gemini-flash-lite-latest"
fallback_model: "gemini-3.1-flash-lite"
extra_fallbacks: ["gemini-3.5-flash-lite"]
```

The client sends the key both as `?key=` and as `x-goog-api-key`, retries transient errors (3 attempts, 2/4/8 s), skips permanent 4xx errors straight to the next model, caches successful JSON under `.cache/`, and falls back to conservative local JSON when every model is unavailable.

## Architecture

```
GitHub Actions (cron hourly, gate at 18:00 EST)
        │
        ▼
GeminiClient ──► ScriptEngine ──► AudioEngine ──► Renderer
(rate limiter,    (topic →       (edge-tts hook/   (Pillow frames,
 cache, retry)    outline →      body/climax,      MoviePy chain,
                  script →       numpy music,      cut/fade, H.264)
                  scenes)        ffmpeg mix)
        │                │                 │
        ▼                ▼                 ▼
  SRT + thumbnail   Release asset      Zapier payload
```

## Pipeline stages

| Stage | File | Output |
| --- | --- | --- |
| LLM layer | `scripts/gemini.py`, `scripts/utils/rate_limiter.py`, `scripts/utils/response_cache.py` | JSON results, 4 s pacing, SHA256 cache |
| Text engine | `scripts/script_engine.py` | topic, outline, script, scenes |
| Audio | `scripts/audio_engine.py` | voiceover WAV, synthesized music, mix |
| Render | `scripts/renderer.py` | H.264 MP4 with AAC |
| Subtitles | `scripts/subtitles.py` | SRT + word-level Reels captions |
| Thumbnail | `scripts/thumbnail.py` | Pillow PNG thumbnail |
| Publish | `scripts/publisher.py` | GitHub Release asset → Zapier webhook |
| Notify | `scripts/utils/notifications.py` | best-effort Gmail email on failure |

## Video specs

| Spec | Long | Reels |
| --- | --- | --- |
| Resolution | 1920×1080 | 1080×1920 |
| FPS | 30 | 30 |
| Codec | H.264 libx264 | H.264 libx264 |
| Video bitrate | 6000k | 8000k |
| Audio | AAC 192 kbps, 48 kHz | AAC 192 kbps, 48 kHz |
| Target duration | ~600 s | ~80 s |
| Captions | Light burned-in text + `.srt` | Burned-in word-level cues |

Visual identity: black `#0A0A0F`, gold `#D4AF37`, white `#FFFFFF`, DejaVu Sans Bold, Pillow gradients, cut/fade transitions only.

## Voices (edge-tts)

| Category | Voice |
| --- | --- |
| crime | en-US-GuyNeural |
| history / world_events | en-US-ChristopherNeural |
| mysteries | en-US-AriaNeural |

Rates: hook `+15%`, body `+0%`, climax `-10%`. Music: NumPy sine chords (`tense` / `sad` / `epic`) mixed at `MUSIC_VOLUME` (default `0.30`).

## Setup (manual checklist)

Repository **Settings → Secrets and variables → Actions**.

**Secrets**

| Name | Purpose |
| --- | --- |
| `GEMINI_API_KEY` | Google Gemini API key (AI Studio) |
| `GH_PAT` | Fine-grained PAT: Contents read/write, Workflows read |
| `ZAPIER_WEBHOOK_URL` | Zapier webhook receiving the publish payload |
| `NOTIFY_EMAIL` | Recipient/sender address for failure emails |
| `GMAIL_APP_PASSWORD` | Gmail App Password (2FA enabled) |

**Variables**

| Name | Default | Meaning |
| --- | --- | --- |
| `DRY_RUN` | `true` | Build artifacts + manifests, skip render and publishing |
| `MUSIC_VOLUME` | `0.30` | Music gain relative to voice |

> Start with `DRY_RUN=true`. Switch to `false` only after the dry run produces `output/run-long.json`, audio WAV, SRT and thumbnail without errors.

## Local run

```bash
python -m pip install -r requirements.txt
sudo apt-get install -y ffmpeg
export GEMINI_API_KEY=... DRY_RUN=true
python scripts/main_long.py     # long pipeline
python scripts/main_reels.py    # vertical reels pipeline
```

Outputs land in `output/`; logs in `logs/run.log`; LLM cache in `.cache/`.

## Zapier payload

```json
{
  "video_url": "https://github.com/.../releases/download/.../video.mp4",
  "title": "string",
  "description": "string",
  "tags": ["..."],
  "thumbnail_url": "string",
  "video_type": "long | reels",
  "scheduled_time": "2026-12-10T18:00:00-05:00"
}
```

Publish retries 3 times; failures are recorded in `output/run.json` and the workflow continues.

## Safety and stability choices

- Banned libraries avoided: no manim, playwright, fluidsynth, soundfile, librosa, scipy, sqlite3, pollinations.
- External calls use timeout 30 s + 3 retries + conservative fallback data.
- Missing API keys degrade gracefully to local fallback content; the pipeline never crashes on one failed call.
- Scheduled GitHub Actions only run on the repository **default branch**; see the deployment note in the final report.

## License

MIT — see `LICENSE`.
