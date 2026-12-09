# Troubleshooting — Video Factory

Each row lists the symptom, likely cause, and the fix. Most fatal paths in the
pipeline have an explicit fallback so a missing optional binary never aborts the
whole run; check `logs/*.log` for the stage that reported the warning.

## Environment and binaries

| Symptom | Likely cause | Fix |
|---|---|---|
| `FileNotFoundError: ffmpeg` or MoviePy cannot read/write video | `ffmpeg` not installed | Local: `sudo apt-get install -y ffmpeg` (macOS: `brew install ffmpeg`). CI installs it in both workflow files automatically. |
| Music stage logs a warning and video has silence | Missing `assets/soundfonts/FluidR3_GM.sf2` or `fluidsynth` binary | Install fluidsynth (`sudo apt-get install -y fluidsynth`) and place the FluidR3_GM.sf2 soundfont under `assets/soundfonts/`. The stage writes a silent fallback track on purpose; it is not a fatal error. |
| `fluidsynth: command not found` even though the soundfont exists | Binary absent, only the file present | Install the system package; verify with `fluidsynth --version`. |
| Fonts render as default bitmap letters | Bebas Neue / Oswald TTF files missing | Download Bebas Neue and Oswald from Google Fonts into `assets/fonts/`. The overlay falls back to DejaVu Sans Bold, then to Pillow's default bitmap font. |

## LLM provider failures

| Symptom | Likely cause | Fix |
|---|---|---|
| Repeated `429 Too Many Requests` from a provider | Free-tier rate limit (OpenRouter 20/min, Groq 30/min, GitHub 15/min) | The client sleeps `5 × attempt` and retries up to 3 times, then moves to the next provider. A `⚠️ Rate limit hit — fallback used` email may be sent. Spread runs out; do not lower the 3 s `RateLimiter` interval. |
| All providers fail with `RuntimeError: All LLM providers failed` | No valid API key present, or all quotas exhausted | Confirm `OPENROUTER_API_KEY`, `GROQ_API_KEY`, `GH_MODELS_TOKEN` are set in GitHub Secrets and locally in `.env`. Check provider dashboards for quota. |
| `Invalid JSON in response` / `No JSON object found` | Model wrapped output in prose or truncated it at `max_tokens` | Retry consumes another provider; increase `max_tokens` for the stage (topic 1200 / outline 2000 / script 6000 / scenes 5000). `parse_json_response` already strips markdown fences. |
| Stage 1 returns no trending data | Wikipedia or Reddit request timed out (30 s timeout) | Non-fatal: the pipeline continues with LLM fallback topics. Check network egress; Reddit may throttle the UA header. |

## Rendering and media

| Symptom | Likely cause | Fix |
|---|---|---|
| Thumbnail background is a dark gradient instead of an AI image | Pollinations.ai request failed or timed out (30 s) | Expected fallback (`assets/thumbnail` `fallback: true`). Retry later; check `image.pollinations.ai` availability; the Pillow text overlay still renders. |
| Workflow times out at 60 min (long) or 30 min (reels) | Heavy Manim scenes or slow MoviePy composition | Reduce Manim usage (keep it 5–10% of scenes), use Pillow-first plans, ensure the runner has cache enabled, run `DRY_RUN=true` to isolate LLM stages from rendering. |
| Rendered video has no audio track | Voiceover generation failed 3× or audio mix failed | Inspect voiceover stage logs; verify `edge-tts` connectivity and that the category voice name is valid. Mix stage logs the exception and raises; silence music fallback does not replace voiceover. |
| Subtitle cues too dense or too sparse | Words-per-cue mismatch (reels 3, long 20) | Check `config/config.yml` → `subtitles.reels_words_per_cue` / `long_words_per_cue`; WordBoundary offsets come from edge-tts and are grouped by `group_words_into_cues`. |
| SRT missing despite `srt_always: true` | Output directory not created before write | The render stage creates the output dir; verify permissions on `output/`; SRT path is returned by `build_srt` and logged. |

## GitHub, publishing, and notifications

| Symptom | Likely cause | Fix |
|---|---|---|
| `git push` in the workflow fails with 403 | `GH_PAT` lacks `repo` / `workflow` scopes, or Actions read-only default | Regenerate the PAT with `repo` and `workflow` scopes; update the `GH_PAT` secret; ensure `permissions: contents: write` is present in the workflow. |
| GitHub Release asset upload fails | PAT lacks `repo` scope, tag exists already, or asset too large | Delete the stale release/tag, retry; the upload step retries before failing the stage. Dry-run (`DRY_RUN=true`) skips network upload entirely. |
| Make.com webhook returns non-2xx | Scenario disabled, wrong URL, or payload schema changed | Stage 6 logs the failure and continues (non-fatal). Open the Make.com scenario, verify the webhook URL secret, replay the run. |
| No success/failure email arrives | `NOTIFY_EMAIL` or `GMAIL_APP_PASSWORD` missing; Gmail 2FA disabled | Enable 2FA on the Gmail account and create an App Password; both values must be repository secrets. SMTP uses `smtp.gmail.com:587` STARTTLS. Notification failures are logged and do not fail the pipeline. |
| Email shows raw or escaped placeholders | Unescaped user content in the HTML body | `notifications._send_email` escapes all user-provided text with `html.escape`; ensure new titles pass through the same helper. |

## Tests and local development

| Symptom | Likely cause | Fix |
|---|---|---|
| `pytest` import error for moviepy/manim/edge-tts | Heavy package not installed locally | Tests target pure logic and import heavy modules lazily; do not import those packages at test module top level. Install only `pytest`, `pytest-mock`, `pytest-asyncio` for logic tests. |
| `python scripts/main_long.py` exits with code 1 | A fatal stage raised; `run.json` records `status: failed` and `error` | Open `logs/long_YYYY-MM-DD.log`; find the `logger.exception` block; fix the listed stage; rerun with `DRY_RUN=true`. |
| `factory_used_topics.json` keeps growing across test runs | Local runs append the topic even in dry-run | Delete the file between local experiments or back it up; production runs intentionally persist history. |
