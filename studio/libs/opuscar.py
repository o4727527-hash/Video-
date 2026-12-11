"""Lemo-Opuscar (https://github.com/lemomo-ai/lemo-opuscar) as a style library.

The studio keeps ONE house look (retro cartoon + motion graphics). Opuscar supplies, per story, a *variant*:
its STYLE.md essence goes into the storyboard prompt (directing / storyboarding logic) and a colour-grade
profile tuned to that style is applied on top of the house look.
"""
import json
import re
from pathlib import Path

# which Opuscar styles suit which content type (all exist in styles/)
STYLE_MAP = {
    "how_it_works": ["microscope", "sketchnote", "map-explainer", "telestrator", "tilt-shift", "paper-popup"],
    "what_if": ["news-package", "telestrator", "microscope", "pop-art", "map-explainer", "tilt-shift"],
    "levels": ["pop-art", "comic-history", "sketchnote", "paper-popup", "vintage-collage"],
    "design_story": ["sketchnote", "engraving", "vintage-collage", "paper-popup", "microscope"],
    "historical_twist": ["ink-wash", "woodcut", "engraving", "silent-film", "gilded-illumination", "comic-history", "newsreel", "ukiyoe"],
    "true_crime": ["halftone-dossier", "visual-investigation", "scratch-film", "spy-titles", "dark-documentary", "security-xray"],
    "world_event": ["news-package", "map-explainer", "newsreel", "telestrator", "transit-map"],
    "oddity": ["sketchnote", "vintage-collage", "microscope", "pop-art", "paper-popup", "tilt-shift"],
}
# colour-grade profile per style: saturation, contrast, tint (RGB multiplier), extra grain
GRADE = {
    "ink-wash": dict(sat=0.62, contrast=1.05, tint=(1.02, 1.0, 0.97), grain=1.0),
    "woodcut": dict(sat=0.7, contrast=1.15, tint=(1.04, 0.98, 0.92), grain=1.3),
    "engraving": dict(sat=0.55, contrast=1.1, tint=(1.03, 1.0, 0.94), grain=1.2),
    "silent-film": dict(sat=0.35, contrast=1.1, tint=(1.06, 1.0, 0.9), grain=1.8),
    "gilded-illumination": dict(sat=1.05, contrast=1.0, tint=(1.06, 1.02, 0.9), grain=0.9),
    "comic-history": dict(sat=1.0, contrast=1.02, tint=(1.0, 1.0, 1.0), grain=1.0),
    "newsreel": dict(sat=0.5, contrast=1.12, tint=(1.04, 1.01, 0.94), grain=1.6),
    "ukiyoe": dict(sat=0.9, contrast=1.0, tint=(1.0, 1.0, 0.98), grain=0.9),
    "halftone-dossier": dict(sat=0.8, contrast=1.15, tint=(1.0, 0.98, 0.96), grain=1.2),
    "visual-investigation": dict(sat=0.75, contrast=1.1, tint=(0.96, 1.0, 1.04), grain=1.1),
    "scratch-film": dict(sat=0.5, contrast=1.15, tint=(1.04, 1.0, 0.92), grain=2.0),
    "spy-titles": dict(sat=0.9, contrast=1.2, tint=(1.04, 0.96, 0.94), grain=1.2),
    "dark-documentary": dict(sat=0.7, contrast=1.18, tint=(0.96, 0.98, 1.04), grain=1.3),
    "security-xray": dict(sat=0.6, contrast=1.1, tint=(0.94, 1.02, 1.04), grain=1.4),
    "news-package": dict(sat=1.05, contrast=1.05, tint=(0.98, 1.0, 1.04), grain=0.8),
    "map-explainer": dict(sat=0.9, contrast=1.0, tint=(1.0, 1.0, 0.98), grain=0.9),
    "telestrator": dict(sat=1.1, contrast=1.05, tint=(1.0, 1.0, 1.0), grain=0.8),
    "transit-map": dict(sat=1.0, contrast=1.0, tint=(1.0, 1.0, 1.0), grain=0.8),
    "sketchnote": dict(sat=0.95, contrast=1.0, tint=(1.02, 1.0, 0.96), grain=1.0),
    "vintage-collage": dict(sat=0.8, contrast=1.05, tint=(1.04, 1.0, 0.92), grain=1.4),
    "microscope": dict(sat=0.85, contrast=1.1, tint=(0.98, 1.02, 1.0), grain=1.0),
    "pop-art": dict(sat=1.25, contrast=1.1, tint=(1.0, 1.0, 1.0), grain=0.9),
    "paper-popup": dict(sat=1.0, contrast=1.0, tint=(1.02, 1.0, 0.98), grain=1.0),
    "tilt-shift": dict(sat=1.15, contrast=1.02, tint=(1.0, 1.0, 1.0), grain=0.8),
}
DEFAULT = dict(sat=1.0, contrast=1.0, tint=(1.0, 1.0, 1.0), grain=1.0)


def available(root):
    r = Path(root) / "styles"
    return sorted(p.name for p in r.iterdir() if (p / "style.json").exists()) if r.exists() else []


def _essence(md_path, limit=900):
    try:
        txt = Path(md_path).read_text(encoding="utf-8")
    except Exception:
        return ""
    m = re.search(r"## 1\..*?\n(.*?)(?=\n## 2\.)", txt, re.S)
    body = (m.group(1) if m else txt)[:limit]
    return re.sub(r"\s+", " ", body).strip()


def pick(root, ctype, seed):
    """Returns {slug, name, line, essence, grade}. Falls back gracefully if the repo is not checked out."""
    have = available(root)
    cands = [s for s in STYLE_MAP.get(ctype, []) if s in have] or have[:1]
    if not cands:
        return {"slug": "house", "name": "House retro cartoon", "line": "", "essence": "", "grade": dict(DEFAULT), "source": "fallback"}
    slug = cands[seed % len(cands)]
    meta = json.loads((Path(root) / "styles" / slug / "style.json").read_text(encoding="utf-8"))
    return {"slug": slug, "name": meta.get("en", slug), "line": meta.get("line", ""),
            "essence": _essence(Path(root) / "styles" / slug / "STYLE.md"), "grade": dict(GRADE.get(slug, DEFAULT)), "source": "lemo-opuscar"}


def director_notes(root, limit=1400):
    """Directing / storyboarding rules from the repo's DIRECTOR.md (first section), for the storyboard prompt."""
    try:
        return re.sub(r"\s+", " ", (Path(root) / "DIRECTOR.md").read_text(encoding="utf-8")[:limit]).strip()
    except Exception:
        return ""
