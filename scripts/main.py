"""End-to-end CLI entrypoint: research -> script -> render -> vision review (max 2 cycles) -> packaging."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any, Dict, List

from packaging.thumbnails import generate_thumbnail
from packaging.titles import generate_title_alternatives, load_style_notes
from research.fetcher import assert_topic_unused, fetch_research_bundle, is_topic_used, mark_topic_used
from research.sources import extract_fact_numbers, save_video_metadata
from review.frame_extract import extract_review_frames
from review.vision_review import apply_vision_fixes, review_rendered_frames
from scripts.generate_script import generate_verified_script
from scripts.render_scenes import render_full_video

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_DEMO_TOPIC = "Great Siege of Malta 1565"


def run_pipeline(
    topic: str,
    demo: bool = False,
    out_dir: str | Path = PROJECT_ROOT / "output",
) -> Dict[str, Any]:
    out_root = Path(out_dir)
    out_root.mkdir(parents=True, exist_ok=True)
    slug = "".join(c.lower() if c.isalnum() else "_" for c in topic).strip("_")[:48] or "video"
    work_dir = out_root / slug
    work_dir.mkdir(parents=True, exist_ok=True)

    # 1. Duplicate topic guard (data/used_topics.json)
    if not demo:
        assert_topic_unused(topic)
    elif is_topic_used(topic):
        # Allow repeated --demo invocations without blocking automated verification
        pass

    # 2. Load analytics feedback notes
    _ = load_style_notes()

    # 3. Research phase (before script generation)
    sources = fetch_research_bundle(topic, allow_offline_demo=demo)
    verified_numbers = sorted(extract_fact_numbers(sources))

    # 4. Script generation + strict factuality check
    script = generate_verified_script(topic=topic, sources=sources, force_demo=demo)
    with open(work_dir / "script.json", "w", encoding="utf-8") as f:
        json.dump(script, f, indent=2)

    # 5. Initial render (720x1280)
    out_mp4 = work_dir / f"{slug}.mp4"
    render_info = render_full_video(
        script=script,
        work_dir=work_dir,
        out_mp4=out_mp4,
        width=720,
        height=1280,
        fps=30,
        seed=42,
    )
    scene_cache = render_info["scene_cache"]

    # 6. Vision review loop (max 2 cycles, re-rendering ONLY failed scenes)
    review_history: List[Dict[str, Any]] = []
    for cycle in range(1, 3):
        review_frames = extract_review_frames(out_mp4, work_dir / f"review_cycle_{cycle}", count=12)
        review_res = review_rendered_frames(review_frames, script, force_fallback=demo)
        review_history.append({"cycle": cycle, "frames_extracted": len(review_frames), "result": review_res})
        if review_res.get("passed", False):
            break
        failed_indices = apply_vision_fixes(script, review_res)
        if not failed_indices:
            break
        render_info = render_full_video(
            script=script,
            work_dir=work_dir,
            out_mp4=out_mp4,
            width=720,
            height=1280,
            fps=30,
            seed=42 + cycle,
            scene_cache=scene_cache,
            only_rerender_indices=failed_indices,
        )
        scene_cache = render_info["scene_cache"]

    # 7. Packaging: 3 titles (<60 chars) + high-contrast 3-word thumbnail
    titles = generate_title_alternatives(topic, script)
    thumb_info = generate_thumbnail(topic, script, work_dir / "thumbnail.png", width=720, height=1280, seed=42)

    # 8. Persist sources, titles, thumbnail to data/meta.json & mark topic used
    meta_entry = save_video_metadata(
        topic=topic,
        sources=sources,
        titles=titles,
        thumbnail_path=thumb_info["path"],
        thumbnail_text=thumb_info["hook_text"],
        video_path=str(out_mp4),
        verified_numbers=verified_numbers,
    )
    mark_topic_used(topic)

    summary = {
        "topic": topic,
        "video_path": str(out_mp4),
        "thumbnail_path": thumb_info["path"],
        "thumbnail_hook": thumb_info["hook_text"],
        "titles": titles,
        "total_duration_sec": render_info["total_duration_sec"],
        "total_frames": render_info["total_frames"],
        "audio_mix": render_info["audio_mix"],
        "review_cycles": len(review_history),
        "review_passed": review_history[-1]["result"].get("passed", True) if review_history else True,
        "sources_count": len(sources),
        "meta_recorded_at": meta_entry["created_at"],
    }
    return summary


def main() -> None:
    parser = argparse.ArgumentParser(description="Stickman Engine v2 historical video pipeline")
    parser.add_argument("--topic", type=str, default=DEFAULT_DEMO_TOPIC, help="Historical topic to produce")
    parser.add_argument("--demo", action="store_true", help="Run end-to-end demo at 720x1280 with offline fallbacks")
    parser.add_argument("--out-dir", type=str, default=str(PROJECT_ROOT / "output"), help="Output directory")
    args = parser.parse_args()

    result = run_pipeline(topic=args.topic, demo=args.demo, out_dir=args.out_dir)
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
