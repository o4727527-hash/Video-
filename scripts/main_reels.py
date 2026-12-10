"""Vynix Factory — Reels orchestrator (1080x1920, ~80s).

Independent vertical pipeline with word-level burned-in captions. It does not
block waiting on the long workflow (GitHub runners cannot share a 10-minute
render); both jobs produce their own scripts and assets.
"""
from __future__ import annotations

import datetime
import sys
import pathlib as _pathlib

# Allow direct execution: python scripts/main_reels.py (GitHub runner entry)
sys.path.insert(0, str(_pathlib.Path(__file__).resolve().parents[1]))

from scripts import publisher
from scripts.audio_engine import build_narration, generate_music, mix_audio
from scripts.gemini import GeminiClient
from scripts.renderer import render_video
from scripts.script_engine import ScriptEngine
from scripts.subtitles import assign_captions_to_scenes, boundaries_to_srt, group_words_for_reels
from scripts.thumbnail import make_thumbnail
from scripts.utils import config_loader as cfg

KIND = "reels"


def main() -> int:
    log = cfg.setup_logging()
    stages: dict = {}
    run = {"kind": KIND, "dry_run": cfg.dry_run(), "stages": stages, "errors": []}
    try:
        client = GeminiClient()
        engine = ScriptEngine(client)

        topic = engine.pick_topic()
        stages["topic"] = topic

        outline = engine.build_outline(topic)
        stages["outline"] = {"title": outline["title"], "tags": outline["tags"]}

        # Short narration: keep hook + climax, condense body into one beat.
        script = engine.build_script(outline)
        for segment in script.get("segments", []):
            if segment.get("label") == "body" and len(segment.get("text", "").split()) > 90:
                words = segment["text"].split()
                segment["text"] = " ".join(words[:90])
        stages["script"] = {"words": script["total_words"], "segments": len(script["segments"])}

        spec = cfg.get("video", KIND, {}) or {}
        target_s = int(spec.get("target_duration_s", 80))
        scenes = engine.build_scenes(script, KIND, target_s)["scenes"]
        stages["scenes"] = len(scenes)

        work = cfg.path("output/work/reels")
        narration = build_narration(script["segments"], topic["category"], work)
        stages["voice"] = {"voice": narration["voice"], "duration_s": round(narration["duration_s"], 2)}

        mood = scenes[0].get("mood", "tense") if scenes else "tense"
        music_path = generate_music(mood, narration["duration_s"] + 2.0, work / "music.wav")
        final_audio = mix_audio(narration["audio"], music_path, cfg.path("output/reels_audio.wav"))

        cues = group_words_for_reels(narration["words"])
        captions = assign_captions_to_scenes(cues, scenes, narration["duration_s"])
        boundaries_to_srt(narration["words"], cfg.path("output/reels.srt"))
        thumb = make_thumbnail(
            outline["title"], topic["category"],
            cfg.path("output/reels_thumbnail.png"), (1080, 1920), cfg.path("assets/logo.png"),
        )

        meta = {
            "title": f"{outline['title']} — Short",
            "description": outline["description"],
            "tags": outline["tags"],
            "topic": topic,
        }
        cfg.write_json(cfg.path("output/meta_reels.json"), meta)

        if cfg.dry_run():
            run["mode"] = "DRY_RUN"
            run["audio"] = str(final_audio)
            run["thumbnail"] = str(thumb)
            run["caption_cues"] = len(cues)
            log.info("DRY_RUN: render and publishing skipped; manifest written")
            return 0

        video = render_video(
            scenes, final_audio, KIND, cfg.path("output/reels.mp4"), captions=captions
        )
        stages["render"] = str(video)

        tag = f"reels-{datetime.date.today().isoformat()}"
        release = publisher.create_release(cfg.env("GH_PAT", ""), tag, str(video), f"Vynix reels {tag}")
        run["release"] = release

        payload = publisher.build_payload(
            release.get("browser_download_url", ""),
            meta["title"], meta["description"], meta["tags"],
            str(thumb), KIND,
        )
        zapier_ok = publisher.post_zapier(cfg.env("ZAPIER_WEBHOOK_URL", ""), payload)
        stages["zapier"] = "sent" if zapier_ok else "failed (logged in run.json)"
        run["payload"] = payload
        return 0

    except Exception as exc:
        log.exception("Reels pipeline failure: %s", exc)
        run["errors"].append(str(exc))
        return 1
    finally:
        cfg.write_json(cfg.path("output/run-reels.json"), run)
        cfg.write_json(cfg.path("output/run.json"), run)


if __name__ == "__main__":
    sys.exit(main())
