# Stickman Engine v2

Data-driven 2D/3D Python stickman video production engine for vertical (720x1280) historical explainers, featuring 22 low-poly worlds, 32 reusable props, expressive articulated rigs, Kokoro-82M TTS, procedural CC0-safe audio mixing, Wikipedia/Wikidata factual grounding, Gemini Vision QA loops, click-worthy packaging, and automated weekly analytics feedback.

---

## Requirements

- **Python**: `3.11+`
- **FFmpeg**: installed and available on `PATH` (for MP4 encoding, frame extraction, and `-14 LUFS` loudness normalization)
- **Python packages** (`requirements.txt`):
  - `numpy==1.26.4`
  - `Pillow==10.4.0`
  - `requests==2.32.3`
  - `google-genai==1.5.0`
  - `kokoro==0.9.2`
  - `soundfile==0.12.1`
  - `pytest==8.3.3`
- **Optional environment variables** (not needed for `--demo`):
  - `GEMINI_API_KEY`: enables live Gemini script generation (`gemini-4-hydrogen`), Gemini Vision 12-frame QA, and AI title generation.

---

## Installation

```bash
cd stickman_engine_v2
python -m venv .venv
source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt
```

Verify `ffmpeg` is available:

```bash
ffmpeg -version
```

---

## Quick Start (One-Command Demo Video)

Run the end-to-end 720x1280 demo pipeline from inside `stickman_engine_v2/`:

```bash
python -m scripts.main --demo
```

This produces:
- `output/great_siege_of_malta_1565/great_siege_of_malta_1565.mp4` (720x1280 @ 30fps with `-14 LUFS` ducked audio)
- `output/great_siege_of_malta_1565/thumbnail.png` (high-contrast 3-word hook thumbnail)
- Updated `data/meta.json` and `data/used_topics.json`

To produce a live researched topic with Gemini:

```bash
export GEMINI_API_KEY="your-api-key"
python -m scripts.main --topic "Battle of Thermopylae 480 BC"
```

---

## Audio & Zero Content ID Policy

All audio produced by `stickman_engine_v2` is **100% safe from Content ID claims**:
- **Voice narration**: Generated locally on CPU with **Kokoro-82M** (`am_michael`, `am_fenrir`, `bf_emma`) configured in `config/voices.json` (with a deterministic pure-Python formant synthesizer fallback for offline environments).
- **Sound effects & ambient beds**: Synthesized procedurally from scratch in `audio/sfx.py` (`whoosh`, `impact`, `pop`, `step`, `sword_clash`, `page_turn`, `coin`, `ui_tick`, plus `wind`, `waves`, `crowd`, `battle`, `hum` beds). Zero third-party or copyrighted audio files are bundled or downloaded.
- **Mixing & Loudness**: `audio/mixer.py` ducks ambient beds under active speech and normalizes the final master track to **-14 LUFS**.

---

## Running Tests

```bash
python -m pytest tests/ -v
# Or with Python standard library unittest:
python -m unittest discover -s tests -v
```

---

## Project Structure

- `config/`: Pure JSON data definitions for 22 worlds (`worlds.json`), 32 3D props (`props.json`), 15+ keyframed animations with 0.2s blend timing (`animations.json`), and 3 Kokoro-82M voices (`voices.json`).
- `engine/`: Core 3D world loader (`world.py`), deterministic character rig with outfits/hair/emotions (`rig.py`), schema validator (`validation.py`), and `<0.3s/frame` CPU software renderer (`renderer.py`).
- `audio/`: Kokoro-82M TTS wrapper (`tts.py`), procedural SFX & world beds (`sfx.py`), and ducking + `-14 LUFS` mixer (`mixer.py`).
- `research/`: Wikipedia/Wikidata fetcher + duplicate topic guard (`fetcher.py`) and strict number/date traceability checker (`sources.py`).
- `review/`: 12-frame FFmpeg extractor (`frame_extract.py`) and Gemini Vision QA with targeted scene re-render suggestions (`vision_review.py`).
- `packaging/`: `<60` char hook-driven title generator (`titles.py`) and 3-word high-contrast thumbnail generator (`thumbnails.py`).
- `scripts/`: End-to-end CLI orchestrator (`main.py`), Gemini prompt/schema generator (`generate_script.py`), and scene rendering pipeline (`render_scenes.py`).
- `tests/`: Unit, determinism, validation, and `<0.3s/frame` performance tests.
- `.github/workflows/`: Weekly YouTube Analytics + Gemini feedback workflow updating `data/style_notes.json`.
- `data/`: Persistent topic history (`used_topics.json`), analytics notes (`style_notes.json`), and video metadata (`meta.json`).
