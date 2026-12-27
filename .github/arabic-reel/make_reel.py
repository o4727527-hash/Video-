"""Send the Drive skill to Gemini, run the script it writes inside a container, check the MP4."""
import json, os, pathlib, re, subprocess, sys, time, zipfile
import requests

TEMP = pathlib.Path(os.environ["RUNNER_TEMP"])
SKILL, WORK = TEMP / "skill", TEMP / "work"
OUT = WORK / "out" / "final.mp4"
KEY = os.environ.get("GEMINI_API_KEY", "").strip()
MODELS = ["gemini-pro-latest", "gemini-flash-latest"]
TEXT = {".md", ".txt", ".py", ".js", ".ts", ".tsx", ".jsx", ".json", ".yaml", ".yml", ".sh", ".html", ".css", ".toml"}


def read_skill():
    for z in [p for p in SKILL.rglob("*") if p.suffix.lower() in (".zip", ".skill")]:
        with zipfile.ZipFile(z) as f:
            f.extractall(z.with_name(z.stem + "_unzipped"))
    parts, total = [], 0
    for p in sorted(SKILL.rglob("*"), key=lambda p: (p.name.upper() != "SKILL.MD", str(p))):
        if not p.is_file():
            continue
        name = p.relative_to(SKILL)
        if p.suffix.lower() in TEXT and total < 600_000:
            body = p.read_text("utf-8", "replace")[:150_000]
            total += len(body)
            parts.append(f"=== FILE /skill/{name} ===\n{body}")
        else:
            parts.append(f"=== ASSET /skill/{name} ({p.stat().st_size} bytes) ===")
    if not parts:
        sys.exit("No files downloaded from the Drive folder. Check that link sharing is on.")
    return "\n".join(parts)


TASK = """You are the producer. Below is a skill (instructions plus files). Follow it to make ONE vertical Reel.
Requirements:
- Arabic narration and Arabic on-screen text (correct right-to-left shaping). These override the skill's language.
- Length between 60 and 80 seconds, 1080x1920, H.264 video and AAC audio.
- Voice: the most human-sounding free Arabic voice available from a GitHub project. edge-tts is installed; pick a natural neural voice such as ar-SA-HamedNeural. No paid APIs, no API keys.
- Do NOT publish or upload anything anywhere.
Environment: Docker, Python 3.12, ffmpeg, node, npm, chromium, Noto Arabic fonts, packages edge-tts pillow arabic-reshaper python-bidi numpy moviepy requests. Internet is available. No GPU. Not root, so no apt. Pillow is built with raqm, so use direction='rtl' OR reshaper+bidi, never both.
The skill folder is read-only at /skill. Write only under /work. The result must be /work/out/final.mp4.
Reply with exactly one Python program in a single ```python code block. It runs from start to end unattended."""


def ask(prompt):
    for model in MODELS:
        for attempt in range(3):
            r = requests.post(
                f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
                headers={"x-goog-api-key": KEY},
                json={"contents": [{"parts": [{"text": prompt}]}],
                      "generationConfig": {"maxOutputTokens": 65536}},
                timeout=900)
            if r.ok:
                parts = r.json().get("candidates", [{}])[0].get("content", {}).get("parts", [])
                text = "".join(p.get("text", "") for p in parts if not p.get("thought"))
                m = re.search(r"```(?:python)?\s*\n(.*)```", text, re.S)
                if m:
                    print("Script written by", model)
                    return m.group(1)
                print(model, "returned no code block")
                continue
            print(model, "HTTP", r.status_code, r.json().get("error", {}).get("status") if r.headers.get("content-type", "").startswith("application/json") else "")
            if r.status_code in (500, 503, 429):
                time.sleep(60)
                continue
            break
    sys.exit("Gemini did not return a script. Check the key and its quota.")


def check():
    if not OUT.is_file():
        return "/work/out/final.mp4 was not created"
    info = json.loads(subprocess.check_output(
        ["ffprobe", "-v", "error", "-show_streams", "-show_format", "-of", "json", str(OUT)]))
    video = [s for s in info["streams"] if s["codec_type"] == "video"]
    audio = [s for s in info["streams"] if s["codec_type"] == "audio"]
    seconds = float(info["format"]["duration"])
    if not video or (video[0]["width"], video[0]["height"]) != (1080, 1920):
        return "video must be 1080x1920"
    if not audio:
        return "there is no audio track"
    if not 60 <= seconds <= 80:
        return f"duration is {seconds:.1f}s, must be 60-80s"
    return ""


def main():
    if not KEY:
        sys.exit("Add the GEMINI_API_KEY secret first.")
    base = TASK + "\n\n" + read_skill()
    prompt = base
    (WORK / "out").mkdir(parents=True, exist_ok=True)
    for round_no in range(1, 6):
        print(f"--- round {round_no}")
        code = ask(prompt)
        (WORK / "build.py").write_text(code, "utf-8")
        OUT.unlink(missing_ok=True)
        # The container gets no environment variables from the runner, so the key never reaches this code.
        try:
            run = subprocess.run(
                ["docker", "run", "--rm", "--name", f"reel{round_no}", "--user", f"{os.getuid()}:{os.getgid()}",
                 "-e", "HOME=/work", "-v", f"{SKILL}:/skill:ro", "-v", f"{WORK}:/work", "-w", "/work",
                 "reel", "python", "build.py"],
                capture_output=True, text=True, errors="replace", timeout=2400)
            log, failed = (run.stdout + run.stderr)[-12000:], run.returncode != 0
        except subprocess.TimeoutExpired:
            subprocess.run(["docker", "kill", f"reel{round_no}"])
            log, failed = "timed out after 40 minutes", True
        problem = "the program failed" if failed else check()
        if not problem:
            print("Video is ready.")
            return
        print("Problem:", problem)
        print(log[-3000:])
        prompt = f"{base}\n\nYour previous program:\n```python\n{code}\n```\nProblem: {problem}\nLog:\n{log}\nReturn the full corrected program."
    sys.exit("No valid video after 5 rounds.")


main()
