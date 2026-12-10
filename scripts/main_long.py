"""Vynix Factory — Long video orchestrator (1920x1080, ~600s).

Pipeline:
  topic -> outline -> script -> scenes -> voiceover (hook/body/climax rates)
  -> numpy music -> mix -> SRT -> thumbnail -> render -> GitHub Release -> Zapier

Every stage is wrapped; DRY_RUN=true builds artifacts and manifests only.
run.json is always written, on success and failure alike.
"""
from __future__ import annotations

import datetime
import sys
import pathlib as _pathlib
from pathlib import Path

# Allow direct execution: python scripts/main_long.py (GitHub runner entry)
sys.path.insert(0, str(_pathlib.Path(__file__).resolve().parents[1]))

from scripts import publisher
from scripts.audio_engine import build_narration, generate_music, mix_audio
from scripts.gemini import GeminiClient
from scripts.renderer import render_video
from scripts.script_engine import ScriptEngine
from scripts.subtitles import boundaries_to_srt
from scripts.thumbnail import make_thumbnail
from scripts.utils import config_loader as cfg

KIND = "long"


def main() -> int:
    log = cfg.setup_logging()
    stages: dict = {}
    run = {"kind": KIND, "dry_run": cfg.dry_run(), "stages": stages, "errors": []}
    try:
        client = GeminiClient()
        engine = ScriptEngine(client)

        topic = engine.pick_topic()
        stages["topic"] = topic
        log.info("Topic: %s (%s)", topic["topic"], topic["category"])

        outline = engine.build_outline(topic)
        stages["outline"] = {"title": outline["title"], "tags": outline["tags"]}

        script = engine.build_script(outline)
        stages["script"] = {"words": script["total_words"], "segments": len(script["segments"])}

        spec = cfg.get("video", KIND, {}) or {}
        target_s = int(spec.get("target_duration_s", 600))
        scenes = engine.build_scenes(script, KIND, target_s)["scenes"]
        stages["scenes"] = len(scenes)

        work = cfg.path("output/work/long")
        narration = build_narration(script["segments"], topic["category"], work)
        stages["voice"] = {"voice": narration["voice"], "duration_s": round(narration["duration_s"], 2)}

        mood = scenes[0].get("mood", "tense") if scenes else "tense"
        music_path = generate_music(mood, narration["duration_s"] + 2.0, work / "music.wav")
        final_audio = mix_audio(narration["audio"], music_path, cfg.path("output/long_audio.wav"))

        boundaries_to_srt(narration["words"], cfg.path("output/long.srt"))
        thumb = make_thumbnail(
            outline["title"], topic["category"],
            cfg.path("output/long_thumbnail.png"), (1280, 720), cfg.path("assets/logo.png"),
        )

        meta = {
            "title": outline["title"],
            "description": outline["description"],
            "tags": outline["tags"],
            "topic": topic,
        }
        cfg.write_json(cfg.path("output/meta_long.json"), meta)

        if cfg.dry_run():
            run["mode"] = "DRY_RUN"
            run["audio"] = str(final_audio)
            run["thumbnail"] = str(thumb)
            log.info("DRY_RUN: render and publishing skipped; manifest written")
            return 0

        video = render_video(scenes, final_audio, KIND, cfg.path("output/long.mp4"))
        stages["render"] = str(video)

        tag = f"long-{datetime.date.today().isoformat()}"
        release = publisher.create_release(cfg.env("GH_PAT", ""), tag, str(video), f"Vynix long video {tag}")
        run["release"] = release

        payload = publisher.build_payload(
            release.get("browser_download_url", ""),
            outline["title"], outline["description"], outline["tags"],
            str(thumb), KIND,
        )
        zapier_ok = publisher.post_zapier(cfg.env("ZAPIER_WEBHOOK_URL", ""), payload)
        stages["zapier"] = "sent" if zapier_ok else "failed (logged in run.json)"
        run["payload"] = payload
        return 0

    except Exception as exc:
        log.exception("Long pipeline failure: %s", exc)
        run["errors"].append(str(exc))
        return 1
    finally:
        cfg.write_json(cfg.path("output/run-long.json"), run)
        cfg.write_json(cfg.path("output/run.json"), run)


if __name__ == "__main__":
    sys.exit(main())
