# Motion Studio

Daily 60–80 s vertical Shorts in one house style (grown-up retro cartoons + motion graphics), made end to end by code:

```
rotation (4 content types, never the same type two days running)
  → Gemini script + storyboard  → fact-check pass (VERIFIED / FIXED / REJECTED)
  → Kokoro-82M voice (am_adam)  → faster-whisper word timings
  → music composed in code      → Librosa beat analysis
  → motion engine (7 repos)     → QA of every scene still (redraw bad ones)
  → MP4 1080×1920 30 fps        → GitHub Release + `videos/<date>_<slug>/` commit "Motion Short …"
  → Zapier zap                  → YouTube (title + description + hashtags + #Shorts)
```

Workflow: `.github/workflows/motion-studio.yml` (new; the older workflows are untouched).
Run locally without any key: `python -m studio.run --stub --out /tmp/o --external /path/to/clones` (silent voice, never publishable).

## Content rotation (`studio/rotation.py`)
`historical_twist → true_crime → world_event → oddity`, picked from the date and bumped if it equals yesterday's type (`studio_state.json`).
Each script: 150–200 words, 26–32 scenes (one every 2–3 s), hook first, twist last, only true facts (a second LLM pass fact-checks; the video is only publishable when the verdict is VERIFIED or FIXED).

## The 7 repos, and what each really does here

| # | Repo | Where | What it does |
|---|------|-------|--------------|
| 1 | [Lemo-Opuscar](https://github.com/lemomo-ai/lemo-opuscar) | `studio/libs/opuscar.py` | Style library. Per story it picks a variant for the content type (ink-wash, woodcut, silent-film, halftone-dossier, news-package, sketchnote, …); that style's STYLE.md essence + DIRECTOR.md notes go into the storyboard prompt, and a matching colour grade is applied over the house look. |
| 2 | [Manim](https://github.com/ManimCommunity/manim) | `studio/libs/manim_scene.py` | Timeline and counter scenes (dates, one striking number), rendered portrait in the house palette. If Manim fails, a PIL renderer draws the same card. |
| 3 | [PixelFX](https://github.com/patch-gg/pixelfx) | `studio/libs/pixelfx_fx.py` | `node tools/render.mjs … --sheet` renders pixel-art explosions, impacts, fire and lightning; they are composited pixel-perfect over crime/battle scenes. |
| 4 | [Librosa](https://github.com/librosa/librosa) | `studio/music.py` | The music bed is analysed (beat tracking + least-squares grid fit); every cut is snapped to a beat (±0.25 s), the camera gets a punch on each beat, whooshes land on the cuts. Captions stay locked to the voice (word timings), not to the beat. |
| 5 | [Video Shotcraft](https://github.com/Vincentwei1021/video-shotcraft) | `studio/libs/shotcraft.py` | Its 124 shot cards are the camera vocabulary the storyboard picks from; each card maps to a camera move (push-in, crash zoom, drift, tilt, pan…). Remotion is **not** used – the recipes are re-implemented in `studio/motion.py`; the beat-sync recipe is `music.analyse()`. |
| 6 | [Blender MCP](https://github.com/ahujasid/blender-mcp) | `studio/libs/blender_special.py` | Special 3D scenes only, off by default (`STUDIO_BLENDER=1` + a `blender` binary). CI cannot run an interactive MCP session, so the same bpy API is driven headless; for hand-made scenes use the MCP addon from the cloned repo. |
| 7 | [React Three Rapier](https://github.com/pmndrs/react-three-rapier) | `studio/physics/`, `studio/libs/rapier_scene.py` | Real 3D rigid-body physics (tower collapse, explosion, falling crates), toon-shaded, stepped frame by frame and captured with Playwright. Used only when a story really falls/collapses/explodes (max once per video). |

## Look (`studio/art`, `studio/motion.py`)
Long-faced, strong-jawed, long-nosed characters with small eyes and heavy brows, ink outlines with hatching, period clothes; bold flat colours with warm light from one side and cool shadow on the other; full-frame backgrounds with haze; wide / medium / close-up mix.
Per frame: slow push-in / pan, breathing, blinking, water glints, lamp flicker, smoke / rain / embers; warm film grain, vignette, paper texture. Captions: 2–3 words, 78 % height, Lilita One, `#F7D21E` with dark outline and soft shadow.
First frame = hook scene with the first caption already visible.

## Quality gate (`render.qa_and_fix`)
Every scene is rendered once and measured (contrast, edge density, character coverage). Scenes that look flat, empty or cluttered are redrawn (new seed / lighting / shot) up to 3 times; contact sheets are uploaded as `qa/stills_*.jpg`.
`publish_ok` is true only with: real Kokoro voice, fact-check VERIFIED/FIXED, QA score ≥ 0.85, duration 60–80 s.

## Publishing
`meta.json` carries title, description, hashtags (+ `#Shorts`), `video_url` (GitHub Release asset) and the gate fields. The Zapier zap "Motion Short → YouTube" fires on commits whose message starts with `Motion Short` and uploads the release video. No tokens are stored in the repo: Gemini uses the repository secret `GEMINI_API_KEY`, GitHub Models uses the built-in `GITHUB_TOKEN`, YouTube/GitHub access lives in the linked Zapier account.


## Art style (v2): clean flat-vector
Default look is a modern flat-vector explainer style (`studio/art/flat/`): big expressive heads, per-story cast, layered night/day backdrops,
desk foreground, cream info cards (`plate` = `Title|green line`), lip-sync mouth shapes driven by word timings, light grain.
Set `STUDIO_STYLE=retro` to get the old hatched-ink renderer.

## 3D mode (Sculta)
`mode=3d` (workflow input or `--mode 3d`): [Sculta](https://github.com/wrong-nebula/sculta) (`npx sculta-3d`, pure-Rust modelling engine) builds watertight GLB scenery per scene
(built-in templates for all 15 locations + optional LLM-written `set3d` landmarks), `studio/physics/stage.html` (three.js, toon shading, ink hulls) renders it with a
procedural cartoon cast (lip-sync, blink, poses) and the shot-card camera moves. Falls back to 2D automatically if Sculta or the stage bundle is missing.
