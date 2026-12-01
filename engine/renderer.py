from __future__ import annotations

import json
import shutil
import subprocess
import tempfile
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from .schema import DEFAULT_OUTPUT_ROOT, STUDIO_ROOT, SceneSpec, VideoProject
from .tts import SubtitleCue, probe_duration, synthesize_scene_voice, write_ass_file, write_srt_file
from .visual import create_fallback_background, render_scene_overlay

VIDEO_EXTS = {".mp4", ".mov", ".mkv", ".webm", ".m4v"}
IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".webp", ".bmp"}


@dataclass
class RenderResult:
    video_path: Path
    srt_path: Path | None
    metadata_path: Path
    duration_sec: float


def _escape_ffmpeg_filter_path(path: Path) -> str:
    # Escape characters significant to FFmpeg filtergraph arguments
    s = str(path).replace("\\", "/")
    s = s.replace(":", "\\:").replace("'", "\\'")
    return s


def _run_ffmpeg(cmd: list[str]) -> None:
    proc = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    if proc.returncode != 0:
        raise RuntimeError(f"FFmpeg failed ({proc.returncode}):\n{proc.stderr[-1800:]}")


def _render_single_scene(
    project: VideoProject,
    scene: SceneSpec,
    scene_idx: int,
    total_scenes: int,
    work_dir: Path,
    threads: int = 6,
) -> tuple[Path, float, list[SubtitleCue]]:
    w, h = project.resolution
    fps = project.fps

    # 1. Voiceover TTS
    voice_mp3 = work_dir / f"scene_{scene_idx:02d}_voice.mp3"
    synth = synthesize_scene_voice(
        text=scene.voiceover,
        voice=project.voice,
        rate=project.speech_rate,
        audio_path=voice_mp3,
    )
    scene_dur = max(synth.duration_sec + scene.pause_after, scene.min_duration)
    total_frames = max(int(round(scene_dur * fps)), fps)

    # 2. Broadcast overlay PNG
    overlay_png = work_dir / f"scene_{scene_idx:02d}_overlay.png"
    render_scene_overlay(project, scene, scene_idx, total_scenes, overlay_png)

    # 3. Subtitles ASS for this scene
    ass_path: Path | None = None
    if project.subtitles and synth.cues:
        ass_path = work_dir / f"scene_{scene_idx:02d}.ass"
        write_ass_file(synth.cues, ass_path, width=w, height=h)

    # 4. Background input (video, image with Ken Burns, or gradient fallback)
    media = Path(scene.media_path) if scene.media_path else None
    is_video_bg = bool(media and media.exists() and media.suffix.lower() in VIDEO_EXTS)
    is_image_bg = bool(media and media.exists() and media.suffix.lower() in IMAGE_EXTS)

    if not is_video_bg and not is_image_bg:
        bg_path = work_dir / f"scene_{scene_idx:02d}_bg.png"
        create_fallback_background(bg_path, w, h, project.theme)
        is_image_bg = True
    else:
        bg_path = media  # type: ignore[assignment]

    out_clip = work_dir / f"scene_{scene_idx:02d}.mp4"

    cmd: list[str] = ["ffmpeg", "-y", "-threads", str(threads)]

    if is_video_bg:
        cmd += ["-stream_loop", "-1", "-i", str(bg_path)]
        bg_filter = (
            f"[0:v]scale={w}:{h}:force_original_aspect_ratio=increase,"
            f"crop={w}:{h},fps={fps},trim=duration={scene_dur:.3f},setpts=PTS-STARTPTS[bg]"
        )
    else:
        # Smooth Ken Burns zoom on 1.25x oversampled image (fast & smooth)
        cmd += ["-i", str(bg_path)]
        ow = int(round(w * 1.25))
        oh = int(round(h * 1.25))
        zoom_step = 0.08 / max(total_frames, 1)
        if scene.zoom_direction == "out":
            z_expr = f"max(1.0,1.08-{zoom_step:.6f}*on)"
        else:
            z_expr = f"min(1.08,1.0+{zoom_step:.6f}*on)"
        bg_filter = (
            f"[0:v]scale={ow}:{oh}:force_original_aspect_ratio=increase,"
            f"crop={ow}:{oh},"
            f"zoompan=z='{z_expr}':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d={total_frames}:s={w}x{h}:fps={fps},"
            f"setsar=1,trim=duration={scene_dur:.3f},setpts=PTS-STARTPTS[bg]"
        )

    cmd += ["-loop", "1", "-t", f"{scene_dur:.3f}", "-i", str(overlay_png)]
    cmd += ["-i", str(synth.audio_path)]

    sub_filter = ""
    final_v_label = "comp"
    if ass_path is not None:
        escaped_ass = _escape_ffmpeg_filter_path(ass_path)
        sub_filter = f";[comp]ass='{escaped_ass}'[vout]"
        final_v_label = "vout"

    filter_complex = (
        f"{bg_filter};"
        f"[bg][1:v]overlay=0:0:shortest=1[comp]"
        f"{sub_filter};"
        f"[2:a]apad=whole_dur={scene_dur:.3f},atrim=0:{scene_dur:.3f},asetpts=PTS-STARTPTS[aout]"
    )

    cmd += [
        "-filter_complex",
        filter_complex,
        "-map",
        f"[{final_v_label}]",
        "-map",
        "[aout]",
        "-t",
        f"{scene_dur:.3f}",
        "-c:v",
        "libx264",
        "-preset",
        "veryfast",
        "-crf",
        "19",
        "-pix_fmt",
        "yuv420p",
        "-c:a",
        "aac",
        "-b:a",
        "192k",
        "-ar",
        "44100",
        "-ac",
        "2",
        str(out_clip),
    ]

    _run_ffmpeg(cmd)
    exact_dur = probe_duration(out_clip)
    return out_clip, exact_dur, synth.cues


def _resolve_output_dir(project: VideoProject) -> Path:
    if project.output_dir:
        base = Path(project.output_dir)
    elif DEFAULT_OUTPUT_ROOT.parent.exists():
        base = DEFAULT_OUTPUT_ROOT / project.project_id / datetime.now().strftime("%Y-%m-%d")
    else:
        base = STUDIO_ROOT / "output" / project.project_id / datetime.now().strftime("%Y-%m-%d")
    base.mkdir(parents=True, exist_ok=True)
    return base


def render_project(project: VideoProject, threads: int = 6) -> RenderResult:
    if not project.scenes:
        raise ValueError("VideoProject must contain at least one scene.")

    out_dir = _resolve_output_dir(project)
    stamp = datetime.now().strftime("%H%M%S")
    stem = project.output_filename.removesuffix(".mp4") if project.output_filename else f"{project.project_id}_{stamp}"
    final_mp4 = out_dir / f"{stem}.mp4"
    final_srt = out_dir / f"{stem}.srt"
    final_meta = out_dir / f"{stem}.json"

    with tempfile.TemporaryDirectory(prefix="video_studio_") as tmp:
        work_dir = Path(tmp)
        clips: list[Path] = []
        durations: list[float] = []
        all_cues: list[SubtitleCue] = []

        total = len(project.scenes)
        for idx, scene in enumerate(project.scenes):
            print(f"[video_studio] Rendering scene {idx + 1}/{total}: {scene.kind} - {scene.title[:48]}", flush=True)
            clip, dur, cues = _render_single_scene(project, scene, idx, total, work_dir, threads=threads)
            print(f"[video_studio] Scene {idx + 1}/{total} done ({dur:.2f}s)", flush=True)
            clips.append(clip)
            durations.append(dur)
            # Store raw cues per scene for timeline offset calculation
            cues_file = work_dir / f"cues_{idx:02d}.json"
            cues_file.write_text(
                json.dumps([{"s": c.start_sec, "e": c.end_sec, "t": c.text} for c in cues], ensure_ascii=False),
                encoding="utf-8",
            )

        # Stitch scenes with smooth xfade + acrossfade
        td = min(project.transition_duration, min(durations) / 4.0) if len(clips) > 1 else 0.0
        stitched_mp4 = work_dir / "stitched.mp4"

        if len(clips) == 1:
            shutil.copy2(clips[0], stitched_mp4)
        else:
            cmd = ["ffmpeg", "-y", "-threads", str(threads)]
            for c in clips:
                cmd += ["-i", str(c)]

            v_parts: list[str] = []
            a_parts: list[str] = []
            running_dur = durations[0]
            prev_v = "[0:v]"
            prev_a = "[0:a]"

            for i in range(1, len(clips)):
                offset = max(running_dur - td, 0.1)
                next_v = f"[v{i}]" if i < len(clips) - 1 else "[vout]"
                next_a = f"[a{i}]" if i < len(clips) - 1 else "[aout]"
                v_parts.append(f"{prev_v}[{i}:v]xfade=transition=fade:duration={td:.3f}:offset={offset:.3f}{next_v}")
                a_parts.append(f"{prev_a}[{i}:a]acrossfade=d={td:.3f}:c1=tri:c2=tri{next_a}")
                prev_v = next_v
                prev_a = next_a
                running_dur = offset + durations[i]

            fc = ";".join(v_parts + a_parts)
            cmd += [
                "-filter_complex", fc,
                "-map", "[vout]",
                "-map", "[aout]",
                "-c:v", "libx264",
                "-preset", "medium",
                "-crf", "20",
                "-pix_fmt", "yuv420p",
                "-c:a", "aac",
                "-b:a", "192k",
                str(stitched_mp4),
            ]
            _run_ffmpeg(cmd)

        total_dur = probe_duration(stitched_mp4)

        # Build master SRT timeline
        master_cues: list[SubtitleCue] = []
        cursor = 0.0
        for idx, dur in enumerate(durations):
            raw = json.loads((work_dir / f"cues_{idx:02d}.json").read_text(encoding="utf-8"))
            for item in raw:
                master_cues.append(SubtitleCue(cursor + item["s"], cursor + item["e"], item["t"]))
            cursor += dur - (td if idx < len(durations) - 1 else 0.0)

        srt_written: Path | None = None
        if master_cues:
            write_srt_file(master_cues, final_srt)
            srt_written = final_srt

        # Mix background music + loudness normalize voice
        music = Path(project.music_path) if project.music_path else None
        if music and music.exists() and project.music_volume > 0:
            fade_start = max(total_dur - 1.6, 0.2)
            cmd = [
                "ffmpeg", "-y", "-threads", str(threads),
                "-i", str(stitched_mp4),
                "-stream_loop", "-1", "-i", str(music),
                "-filter_complex",
                (
                    f"[0:a]loudnorm=I=-16:TP=-1.5:LRA=11[voice];"
                    f"[1:a]atrim=0:{total_dur:.3f},volume={project.music_volume:.3f},"
                    f"afade=t=in:st=0:d=0.6,afade=t=out:st={fade_start:.3f}:d=1.5[bg];"
                    f"[voice][bg]amix=inputs=2:duration=first:dropout_transition=2:normalize=0[aout]"
                ),
                "-map", "0:v",
                "-map", "[aout]",
                "-c:v", "copy",
                "-c:a", "aac",
                "-b:a", "192k",
                "-movflags", "+faststart",
                str(final_mp4),
            ]
            _run_ffmpeg(cmd)
        else:
            cmd = [
                "ffmpeg", "-y", "-threads", str(threads),
                "-i", str(stitched_mp4),
                "-af", "loudnorm=I=-16:TP=-1.5:LRA=11",
                "-c:v", "copy",
                "-c:a", "aac",
                "-b:a", "192k",
                "-movflags", "+faststart",
                str(final_mp4),
            ]
            _run_ffmpeg(cmd)

        final_dur = probe_duration(final_mp4)
        project.save_json(final_meta)

        return RenderResult(
            video_path=final_mp4,
            srt_path=srt_written,
            metadata_path=final_meta,
            duration_sec=final_dur,
        )
