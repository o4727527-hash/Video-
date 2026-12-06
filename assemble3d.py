#!/usr/bin/env python3
"""
Part 4b: ASSEMBLE job. chunk videos -> silent film -> + voice + music/SFX + one-word captions -> final QA -> files.
Expects: plan/ (plan.json, voice.wav, words.json, script.txt, meta_partial.json) and chunks/chunk_N.mp4
Real mode writes videos/<date>_<slug>/ (approved) or rejected/<date>_<slug>/ ; test mode writes logs/e2e/.
"""
import os, sys, json, subprocess, shutil, pathlib, re, glob
MODE = os.getenv("MODE", "test")
if MODE == "test":
    os.environ["TEST_MODE"] = "1"
import generate as G
import qa3d
from PIL import Image, ImageDraw, ImageFont

ROOT = pathlib.Path(__file__).parent
PLAN = ROOT / "plan"
TMP = ROOT / "_tmp"
shutil.rmtree(TMP, ignore_errors=True)
TMP.mkdir(parents=True)
plan = json.loads((PLAN / "plan.json").read_text())
meta0 = json.loads((PLAN / "meta_partial.json").read_text())
words = [tuple(w) for w in json.loads((PLAN / "words.json").read_text())]
script = (PLAN / "script.txt").read_text()
dur = meta0["duration"]
W, H, FPS = plan["W"], plan["H"], plan["fps"]


def run(cmd):
    subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)


# 1) join chunks
chunks = sorted(glob.glob(str(ROOT / "chunks" / "**" / "chunk_*.mp4"), recursive=True),
                key=lambda p: int(re.search(r"chunk_(\d+)\.mp4", p).group(1)))
print("chunks:", len(chunks), "expected:", len(plan["chunks"]))
if len(chunks) != len(plan["chunks"]):
    G.log(f"missing chunks: found {len(chunks)} of {len(plan['chunks'])}")
(TMP / "list.txt").write_text("".join(f"file '{c}'\n" for c in chunks))
silent = TMP / "silent.mp4"
run(["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(TMP / "list.txt"), "-c", "copy", str(silent)])

# 2) captions + sound
G.make_ass(words, TMP / "captions.ass") if W == 1080 else None
if W != 1080:                                              # test mode renders smaller: scale the caption canvas
    G.W, G.H = W, H
    G.make_ass(words, TMP / "captions.ass")
G.make_bed(dur, plan["scenes"], TMP)
final = TMP / "final.mp4"
fonts = ROOT / "fonts"
vf = f"subtitles={TMP / 'captions.ass'}:fontsdir={fonts}"
for crf in (20, 24, 28, 32, 36):
    run(["ffmpeg", "-y", "-i", str(silent), "-i", str(PLAN / "voice.wav"), "-i", str(TMP / "bed.wav"),
         "-filter_complex", "[1:a]volume=1.0[v];[2:a]volume=1.0[m];[v][m]amix=inputs=2:duration=first:normalize=0[a]",
         "-vf", vf, "-map", "0:v", "-map", "[a]", "-c:v", "libx264", "-preset", "medium", "-crf", str(crf),
         "-maxrate", "10M", "-bufsize", "20M", "-pix_fmt", "yuv420p", "-r", str(FPS),
         "-c:a", "aac", "-b:a", "160k", "-t", f"{dur:.2f}", str(final)])
    print(f"crf {crf}: {final.stat().st_size / 1e6:.1f} MB")
    if final.stat().st_size < 90 * 1024 * 1024:
        break

# 3) final quality review on frames of the finished film
frames = []
for i in range(8):
    t = 0.5 + i * (dur - 1.0) / 7
    p = TMP / f"qa_{i}.png"
    run(["ffmpeg", "-y", "-ss", f"{t:.2f}", "-i", str(final), "-frames:v", "1", str(p)])
    frames.append(str(p))
score, problems, ran = qa3d.review(frames, str(TMP))
if not ran:
    score = meta0.get("preview_score", 0)
passed = score >= G.MIN_QA_SCORE and len(chunks) == len(plan["chunks"])
print("final QA:", score, ran, problems, "passed:", passed)

# 4) metadata + thumbnail
title = meta0["title"]
try:
    meta = G.ask(f"For a YouTube Short about: {meta0['topic']}\nScript: {script}\nReturn JSON: "
                 '{"title":"viral title under 70 characters","thumb_text":"3-4 word punchy thumbnail text",'
                 '"description":"2-3 sentence description based only on facts in the script","hashtags":["#HistoryShorts",'
                 '"#TrueHistory","#AnimatedHistory","plus 2-3 topic hashtags"]}', as_json=True)
    if not isinstance(meta, dict) or "title" not in meta:
        raise ValueError("bad meta")
except Exception:
    meta = {"title": title, "thumb_text": title[:30], "description": "", "hashtags": ["#HistoryShorts", "#TrueHistory"]}
date = G.TODAY
slug = G.slugify(title)
if MODE == "test":
    out_dir = ROOT / "logs" / "e2e"
else:
    out_dir = ROOT / ("videos" if passed else "rejected") / f"{date}_{slug}"
shutil.rmtree(out_dir, ignore_errors=True)
out_dir.mkdir(parents=True, exist_ok=True)
shutil.copy(final, out_dir / "video.mp4")
(out_dir / "script.txt").write_text(script)
try:
    fr = TMP / "thumb.png"
    run(["ffmpeg", "-y", "-ss", "1.0", "-i", str(final), "-frames:v", "1", str(fr)])
    img = Image.open(fr).convert("RGB")
    cw = img.width
    img = img.crop((0, int(img.height * 0.28), cw, int(img.height * 0.28) + int(cw * 9 / 16))).resize((1280, 720))
    d = ImageDraw.Draw(img)
    fp = str(fonts / "LilitaOne-Regular.ttf") if (fonts / "LilitaOne-Regular.ttf").exists() else "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
    f = ImageFont.truetype(fp, 120)
    lines, line = [], ""
    for wd in str(meta.get("thumb_text", title)).split():
        if d.textlength((line + " " + wd).strip(), font=f) > 1150:
            lines.append(line)
            line = wd
        else:
            line = (line + " " + wd).strip()
    lines.append(line)
    y = 720 - 40 - len(lines) * 135
    for ln in lines:
        d.text(((1280 - d.textlength(ln, font=f)) / 2, y), ln, font=f, fill=(255, 255, 255), stroke_width=9, stroke_fill=(0, 0, 0))
        y += 135
    img.save(out_dir / "thumbnail.jpg", quality=92)
except Exception as e:
    G.log(f"thumbnail failed: {repr(e)[:150]}")
meta.update({"topic": meta0["topic"], "date": date, "video": "video.mp4", "thumbnail": "thumbnail.jpg", "duration_sec": round(dur, 1),
             "engine": "blender-3d", "mode": MODE, "factcheck": meta0["factcheck"], "qa_score": score, "qa_vision": ran,
             "qa_problems": problems, "preview_score": meta0.get("preview_score"), "publish_ok": bool(passed and MODE == "real")})
(out_dir / "meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2))

used_file = ROOT / "used_topics.json"
used = json.loads(used_file.read_text()) if used_file.exists() else []
if MODE == "real":
    used.append(title)
    used_file.write_text(json.dumps(used, ensure_ascii=False, indent=2))
G.write_run_log("ok" if passed else "rejected-by-quality-gate", meta0["topic"])
(ROOT / "status.txt").write_text("OK" if (passed and MODE == "real") else ("TEST" if MODE == "test" else "REJECTED"))
print("DONE ->", out_dir)
