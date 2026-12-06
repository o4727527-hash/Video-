"""Quality review of 3D frames with a vision model (Gemini, falling back to GitHub Models)."""
import os, json
from PIL import Image
import generate as G

PROMPT = ("These are frames (in film order) from a vertical animated history Short. The target style is a polished 3D "
          "stick-figure story animation like popular 'cartoon history' channels: characters with big round heads, thin "
          "limbs and coloured bodies acting out the story with clear poses and faces, rich colourful 3D environments with "
          "depth and good lighting, dynamic camera angles, and visible effects (smoke, fire, explosions) when something "
          "happens. Score 1-10 how well these frames match that style and quality. Penalise: empty or flat scenes, "
          "characters missing/tiny/cut off/overlapping, floating or broken parts, ugly or glitchy rendering, very dark or "
          "blown-out lighting, repetitive identical scenes, boring static compositions. "
          'Return JSON {"score":1-10,"problems":["specific fixes for the director"]}.')


def sheet(paths, out, cols=4, tw=270):
    ims = [Image.open(p).convert("RGB") for p in paths]
    th = int(ims[0].height * tw / ims[0].width)
    rows = (len(ims) + cols - 1) // cols
    s = Image.new("RGB", (cols * tw, rows * th), (20, 20, 20))
    for i, im in enumerate(ims):
        s.paste(im.resize((tw, th)), ((i % cols) * tw, (i // cols) * th))
    s.save(out)
    return out


def review(image_paths, tmp_dir):
    """image_paths: ordered list of PNG paths. Returns (score, problems, ran)."""
    if G.TEST_MODE:
        return 8, [], True
    n = len(image_paths)
    pick = [image_paths[int(i * (n - 1) / max(1, min(n, 12) - 1))] for i in range(min(n, 12))]
    sheets = []
    for k in range(0, len(pick), 6):
        sheets.append(sheet(pick[k:k + 6], os.path.join(tmp_dir, f"qa_sheet_{k // 6}.png"), cols=3, tw=300))
    try:
        r = G.ask(PROMPT, as_json=True, images=[G.png_part(p) for p in sheets])
        return float(r.get("score", 0)), r.get("problems", []), True
    except Exception as e:
        G.log(f"vision review failed: {str(e)[:150]}")
        return 0, ["vision review could not run"], False
