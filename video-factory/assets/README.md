# assets/

This directory holds **binary assets that are intentionally gitignored**. The
source code treats them as optional inputs with safe fallbacks, so the
repository stays small and free of large proprietary or redistributable files.

## Layout

```
assets/
├── README.md            this file
├── logo.png             channel logo placeholder (80x80, generated; replace freely)
├── soundfonts/
│   └── .gitkeep
└── fonts/
    └── .gitkeep
```

## Files to place manually

| Path | Purpose | Source |
|---|---|---|
| `assets/soundfonts/FluidR3_GM.sf2` | General MIDI soundfont rendered by fluidsynth into generated music | FluidR3_GM.sf2 mirrors (e.g. musical-artifacts.com) |
| `assets/fonts/BebasNeue-Regular.ttf` | Primary thumbnail title font | Google Fonts — Bebas Neue |
| `assets/fonts/Oswald-Regular.ttf` | Secondary thumbnail font fallback | Google Fonts — Oswald |
| `assets/logo.png` | 80×80 watermark placed bottom-right of thumbnails | Replace with the real channel logo (keep 80×80 or let the overlay resize) |

## Why these are gitignored

`.gitignore` excludes `assets/soundfonts/*.sf2` and `assets/fonts/*.ttf|*.otf`
because:

- Soundfonts are several megabytes and are reused from system packages/CDNs.
- Fonts retain OFL/Apache licensing terms that belong with the font package,
  not this repository.
- GitHub-hosted runners download/reinstall system audio packages each run;
  storing binaries in git slows every `git fetch`.

## Fallbacks when assets are absent

- **No soundfont / no fluidsynth:** the music generator writes a silent or
  near-silent WAV track and logs a warning; the pipeline continues.
- **No thumbnail font:** the font loader tries Bebas Neue, then Oswald, then
  DejaVu Sans Bold, then Pillow's built-in default bitmap font.
- **No AI thumbnail image:** Pollinations failure falls back to a generated
  dark gradient background; title text still renders.
