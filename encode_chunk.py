"""Encodes the frames of one chunk into chunk_N.mp4.   python3 encode_chunk.py plan/plan.json N frames out.mp4"""
import sys, json, subprocess
plan, n, frames, out = sys.argv[1], int(sys.argv[2]), sys.argv[3], sys.argv[4]
P = json.load(open(plan))
c = P["chunks"][n]
subprocess.run(["ffmpeg", "-y", "-v", "error", "-framerate", str(P["fps"]), "-start_number", str(c["start"]),
                "-i", f"{frames}/frame_%05d.png", "-frames:v", str(c["end"] - c["start"]),
                "-c:v", "libx264", "-preset", "fast", "-crf", "14", "-pix_fmt", "yuv420p", out], check=True)
print("encoded", out)
