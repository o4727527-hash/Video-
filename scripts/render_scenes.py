"""Scene rendering pipeline: TTS, SFX, ambient beds, -14 LUFS mix, and 720x1280 MP4 assembly."""

from __future__ import annotations

import wave
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from audio.mixer import mix_audio_tracks
from audio.sfx import build_sfx_timeline_wav, render_ambient_wav
from audio.tts import synthesize_narration
from engine.renderer import FrameRenderer, encode_video_ffmpeg
from engine.rig import CharacterSpec
from engine.world import load_world


def _concat_wavs(wav_paths: List[Path], out_wav: Path) -> Tuple[str, List[float]]:
    out_wav.parent.mkdir(parents=True, exist_ok=True)
    durations: List[float] = []
    params = None
    chunks: List[bytes] = []
    for p in wav_paths:
        with wave.open(str(p), "rb") as wf:
            if params is None:
                params = wf.getparams()
            n_frames = wf.getnframes()
            sr = wf.getframerate()
            durations.append(n_frames / float(sr))
            chunks.append(wf.readframes(n_frames))
    assert params is not None
    with wave.open(str(out_wav), "wb") as out_wf:
        out_wf.setparams(params)
        for c in chunks:
            out_wf.writeframes(c)
    return str(out_wav), durations


def _build_characters(scene: Dict[str, Any], prev_actions: Dict[str, str]) -> List[CharacterSpec]:
    chars: List[CharacterSpec] = []
    raw_chars = scene.get("characters", [])
    n = max(1, len(raw_chars))
    for i, c in enumerate(raw_chars):
        name = str(c["name"])
        default_x = -0.75 + i * (1.5 / max(1, n - 1)) if n > 1 else 0.0
        pos = tuple(float(v) for v in c.get("pos", [default_x, 0.0, 5.2]))
        action = str(c.get("action", "idle"))
        chars.append(
            CharacterSpec(
                name=name,
                height=float(c.get("height", 1.0)),
                build=str(c.get("build", "average")),
                outfit=str(c.get("outfit", "coat")),
                hair_style=str(c.get("hair_style", "short")),
                emotion=str(c.get("emotion", "neutral")),
                pos=(pos[0], pos[1], pos[2]),
                yaw_deg=float(c.get("yaw_deg", 12.0 if i == 0 else -12.0)),
                action=action,
                prev_action=prev_actions.get(name),
                blend_elapsed=0.0,
                primary_color=str(c.get("primary_color", "#c0392b" if i == 0 else "#1f4e5a")),
                accent_color=str(c.get("accent_color", "#d4af37")),
            )
        )
        prev_actions[name] = action
    return chars


def render_full_video(
    script: Dict[str, Any],
    work_dir: str | Path,
    out_mp4: str | Path,
    width: int = 720,
    height: int = 1280,
    fps: int = 30,
    seed: int = 42,
    scene_cache: Optional[Dict[int, List[bytes]]] = None,
    only_rerender_indices: Optional[List[int]] = None,
) -> Dict[str, Any]:
    """Render scenes (supporting selective re-rendering of failed scenes) and mix audio."""
    work = Path(work_dir)
    work.mkdir(parents=True, exist_ok=True)
    voice = str(script.get("voice", "am_michael"))
    scenes = script.get("scenes", [])
    if scene_cache is None:
        scene_cache = {}

    # 1. Synthesize per-scene TTS so frame counts match narration precisely
    scene_wavs: List[Path] = []
    tts_backends: List[str] = []
    for idx, sc in enumerate(scenes):
        swav = work / f"tts_scene_{idx:02d}.wav"
        info = synthesize_narration(str(sc["narration"]), swav, voice=voice, allow_fallback=True)
        scene_wavs.append(swav)
        tts_backends.append(str(info["backend"]))

    narration_wav, scene_durations = _concat_wavs(scene_wavs, work / "narration_full.wav")
    total_dur = sum(scene_durations)

    # 2. Build ambient bed & timed SFX cues
    first_world = load_world(str(scenes[0]["world"]), seed=seed)
    ambient_wav = render_ambient_wav(first_world.ambient_bed, total_dur + 0.5, work / "ambient.wav", seed=seed)

    cues: List[Dict[str, object]] = []
    cursor_t = 0.0
    for idx, sc in enumerate(scenes):
        sfx_name = str(sc.get("sfx", "whoosh" if idx > 0 else "impact"))
        cues.append({"time_sec": round(cursor_t + 0.05, 3), "sfx": sfx_name, "gain_db": 0.0})
        cursor_t += scene_durations[idx]
    sfx_wav = build_sfx_timeline_wav(cues, total_dur + 0.5, work / "sfx_timeline.wav", seed=seed)

    mixed_info = mix_audio_tracks(
        narration_wav=narration_wav,
        ambient_wav=ambient_wav,
        sfx_wav=sfx_wav,
        out_wav=work / "mixed_audio.wav",
        target_lufs=-14.0,
    )

    # 3. Render 720x1280 frames per scene (reusing cache for passed scenes)
    renderer = FrameRenderer(width=width, height=height)
    prev_actions: Dict[str, str] = {}
    all_frames: List[bytes] = []

    for idx, sc in enumerate(scenes):
        dur = scene_durations[idx]
        n_frames = max(1, int(round(dur * fps)))
        chars = _build_characters(sc, prev_actions)

        if only_rerender_indices is not None and idx not in only_rerender_indices and idx in scene_cache:
            frames_for_scene = scene_cache[idx]
        else:
            extra_props = [{"name": p} if isinstance(p, str) else p for p in sc.get("props", [])]
            world = load_world(str(sc["world"]), seed=seed + idx * 13, extra_props=extra_props)
            cam = str(sc.get("camera", "medium"))
            caption = str(sc.get("caption", ""))
            frames_for_scene = []
            for fi in range(n_frames):
                t_local = fi / float(fps)
                for ch in chars:
                    ch.blend_elapsed = t_local
                rgb = renderer.render_frame_rgb(
                    world=world,
                    characters=chars,
                    camera_preset=cam,
                    t=t_local,
                    duration=dur,
                    caption=caption,
                    seed=seed + idx * 100,
                )
                frames_for_scene.append(rgb)
            scene_cache[idx] = frames_for_scene

        all_frames.extend(frames_for_scene)

    mp4_path = encode_video_ffmpeg(
        frames=all_frames,
        out_mp4=str(out_mp4),
        audio_wav=str(mixed_info["wav_path"]),
        width=width,
        height=height,
        fps=fps,
    )

    return {
        "mp4_path": mp4_path,
        "total_duration_sec": round(total_dur, 2),
        "total_frames": len(all_frames),
        "scene_durations": [round(d, 3) for d in scene_durations],
        "tts_backends": sorted(set(tts_backends)),
        "audio_mix": mixed_info,
        "scene_cache": scene_cache,
    }
