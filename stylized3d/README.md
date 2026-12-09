# Stylized Animated-Film 3D Video Engine (Blender 4.0.2)

Automated headless pipeline that assembles openly licensed (CC0 / Public Domain) 3D characters, environments, props, HDRIs, and animations into polished vertical short videos (`1080x1920`, `24 fps`, `30–60 s`) rendered with Cycles on CPU inside GitHub Actions (`ubuntu-24.04`).

## Architecture Overview

The engine is an **assembler**, not a procedural geometry generator:
1. **Plan & Schema (`engine/enums.py`, `engine/schema.py`)**: Validates `plan.json` scenes, shots, moods, camera moves, and character placements. Exports all enums in one module for LLM prompt embedding.
2. **Estimator (`engine/estimator.py`)**: Computes render budget (`<= 90 s/frame` target, 6 h GitHub Actions limit) and auto-selects `fps` (`12/18/24`) and Cycles samples, supporting `"on twos"` (`12 fps`) + optional `ffmpeg minterpolate`.
3. **Asset Manager (`engine/assets.py`, `config/assets.json`, `engine/ai_mesh_provider.py`)**: Resolves CC0 asset IDs, downloads with retries, verifies SHA-256 checksums, caches in `~/.cache/engine_assets`, normalizes scale/origin/orientation on import, and falls back to procedural placeholders on download failure so jobs never crash. Includes an abstract AI mesh provider interface (disabled by default).
4. **Scene Builder (`engine/scene_builder.py`)**: Imports environment, characters, and props; snaps objects to ground via raycast; resolves overlaps; scatters background props; applies bundled animation clips and eye look-at constraints.
5. **Look-Dev & Lighting (`engine/look.py`, `engine/lighting.py`)**: Unifies materials to soft Principled BSDF (with Blender 4.0 `Subsurface Weight` for skin) or optional toon ramp, adds inverted-hull or Freestyle outlines, and sets up HDRI + 3-point key/fill/rim rigs across 6 mood presets.
6. **Camera & Compositor (`engine/camera.py`, `engine/compositor.py`)**: Bezier-path camera moves (`dolly`, `orbit`, `push_in`, `crane`, `handheld`), 35–85 mm lenses, auto-focus DOF, AgX/Filmic color management, bloom/glare, vignette, and subtle film grain.
7. **Chunk Render & Encode (`render_chunk.py`, `encode_chunk.py`)**: Resumable frame rendering with per-frame timing logs and `errors.txt`, plus `ffmpeg` chunk encoding with optional temporal denoising (`hqdn3d` / `atadenoise`) and half-res upscaling.
8. **QA & Auto-Rerender (`qa/check_frames.py`, `qa/rerender_failed.py`)**: Samples 12 frames, detects blank/black frames, fireflies, missing characters, and out-of-frame subjects, and re-renders only failed scenes.
9. **CI/CD (`.github/workflows/make-short-3d.yml`)**: `gate -> plan -> render (matrix) -> assemble -> report`, caching assets and optional official Blender 4.0.2 tarball, publishing final MP4 to GitHub Releases.

## Quick Start

### 1. Run Non-Blender Unit Tests
```bash
pip install -r requirements.txt
pytest -q
```

### 2. Verify / Populate Asset Manifest URLs & Checksums
```bash
python3 scripts/verify_assets.py --manifest config/assets.json --write-hashes
```

### 3. Generate a Sample Plan
```bash
python3 scripts/make_plan_sample.py --out plan/plan.json
```

### 4. Run Blender Smoke Test (Primitives Only, No Downloads)
```bash
blender -b -P tests/smoke_blender.py
```

### 5. Render & Encode a Chunk
```bash
blender -b -P render_chunk.py -- plan=plan/plan.json mode=chunk chunk=0 out=frames
python3 encode_chunk.py plan/plan.json 0 frames out_chunk_0.mp4
```

### 6. Build Distribution ZIP
```bash
python3 build_zip.py --out stylized-3d-engine.zip
```
