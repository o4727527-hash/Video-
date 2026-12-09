# Changelog

All notable changes to Video Factory are documented in this file.

Format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/).

## [1.0.0] - 2025-12-09

### Added

- **Stage 1 — Topic Selection:** Wikipedia "on this day" + Reddit r/todayilearned
  trending sources, LLM topic picker (temperature 0.9, JSON mode), dedup against
  `used_topics.json`, topic validation.
- **Stage 2 — Outline:** documentary outline generator with four narrative
  styles (netflix, investigative, explainer, storytelling), 5–7 beats,
  target-duration validation, template fallback on LLM failure.
- **Stage 3 — Script:** full voiceover script generator (temperature 0.8),
  per-beat word counts, pace, music mood, estimated duration, validation
  against word-rate targets, chunked/condensed fallback path.
- **Stage 4 — Scene Planning:** visual scene planner (temperature 0.6) using
  pillow / matplotlib / manim techniques; transition ratios (70% cut, 15% fade,
  10% Ken Burns, 5% glitch); duration-sum validation with tolerance; simple
  fallback scene plan.
- **Stage 5 — Rendering:** procedural MIDI music (midiutil + fluidsynth, six
  moods with scales/tempos/progressions), edge-tts voiceover with per-category
  voices and pace rates, voice/music audio mix with 2 s fades, Pillow scene
  renderer, MoviePy composition with cuts/fades/Ken Burns/glitch, SRT subtitle
  generation (word-level reels, sentence-level long), burned-in reels subtitles,
  libx264 encode at configured bitrates.
- **Stage 6 — Upload:** GitHub Release creation + asset upload via GH_PAT,
  Make.com webhook (retry up to 3, non-fatal on failure), SQLite status update,
  success/failure/rate-limit email notifications via Gmail SMTP STARTTLS.
- **LLM client:** provider fallback chain OpenRouter → Groq → GitHub Models;
  3 retries per provider with exponential backoff (1 → 2 → 4 → 8 s); 429
  handled with `5 * attempt` backoff; other 4xx move to next provider; SHA-256
  filesystem response cache (`.cache/`); 3 s rate limiter; safe JSON parser
  stripping markdown fences.
- **Database:** SQLite (`data/topics.db`) with `videos`, `beats`, `runs`
  tables, WAL mode, statistics helpers.
- **Thumbnails:** Pollinations.ai image fetch (30 s timeout) with dark gradient
  fallback; Pillow title overlay in Bebas Neue / Oswald / DejaVu fallback chain;
  white text with gold `#D4AF37` shadow; 1280×720 long and 1080×1920 reels;
  80×80 logo watermark bottom-right.
- **Workflows:** `long-video.yml` (hourly cron gated to 18:00 America/New_York,
  60 min timeout), `reels.yml` (30 min timeout), `weekly-analytics.yml`
  (cron `0 9 * * 1`, Monday 09:00 UTC), `notify.yml` (`workflow_call` email
  step).
- **Tests:** pytest suite covering RateLimiter, ResponseCache,
  `parse_json_response`, music scale/chord builders, SRT formatting and cue
  grouping, scene duration validation, pure render helpers; external services
  mocked; heavy modules imported lazily.
- **Documentation:** README, `docs/setup.md`, `docs/architecture.md`,
  `docs/troubleshooting.md`, `SETUP_INSTRUCTIONS.md`, CONTRIBUTING guide.

### Notes

- Production publishing to YouTube itself runs inside Make.com (webhook
  receiver); the repository produces the rendered MP4, SRT, thumbnail and
  metadata payload.
- Binary assets (soundfont TTF/SF2 fonts) are installed manually; see
  `docs/setup.md`.
