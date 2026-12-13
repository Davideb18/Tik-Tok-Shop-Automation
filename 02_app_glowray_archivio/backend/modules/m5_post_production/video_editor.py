"""Multi-Fragment CapCut-Grade 1080x1920 H.264 + AAC Video Editor (Modulo 5).

Supports BOTH:
1. `stitch_video_fragments`: Stitches real 9:16 `.mp4` video clips (from Google Veo 3.1,
   Higgsfield/Kling, or mined from `VIDEO CAP CUT/Glowy`), decoding real video motion at
   30fps and burning clean CapCut-style white bold stroke text (`draw_tiktok_overlay_text`).
2. `render_multiscene_video`: Animates photorealistic keyframes when running without
   external video fragments, supporting both `SILENT_TRENDING_BEAT` (clean CapCut look,
   zero bottom karaoke clutter) and `SPOKEN_ITALIAN_VOICEOVER`.
"""

import logging
import math
import struct
import subprocess
import wave
from pathlib import Path
from typing import List, Optional, Tuple
from PIL import Image, ImageOps

from backend.core import schemas
from backend.modules.m5_post_production.carousel_builder import (
    CANVAS_H,
    CANVAS_W,
    draw_tiktok_overlay_text,
)
from backend.modules.m5_post_production.tts_engine import (
    SynthesizedAudioTrack,
    WordTiming,
    format_srt_timestamp,
    get_ffmpeg_binary,
)

logger = logging.getLogger(__name__)


class TikTokVideoEditor:
    """Assembles real video fragments or photorealistic scenes into a native 9:16 .mp4."""

    def render_hybrid_multifragment_video(
        self,
        scene_video_fragments: List[Optional[Path]],
        base_scene_images: List[Path],
        slides: List[schemas.PlannedSlide],
        output_mp4_path: Path,
        audio_mode: schemas.AudioMode = schemas.AudioMode.SILENT_TRENDING_BEAT,
        scene_audio_tracks: Optional[List[SynthesizedAudioTrack]] = None,
        fps: int = 30,
        variation_seed: Optional[int] = None,
    ) -> Tuple[Path, Path, Path]:
        """Stitch real MP4 video fragments (and/or animated keyframes) with clean CapCut stroke text.

        When `variation_seed` is provided, applies subtle organic anti-duplicate mutations
        (micro-crop, playback tempo 0.97-1.03x, subtle warm/cool exposure grade, fresh metadata)
        so Combinatorial Batch videos have distinct visual/binary fingerprints on TikTok.
        """
        output_mp4_path = Path(output_mp4_path)
        output_mp4_path.parent.mkdir(parents=True, exist_ok=True)
        work_dir = output_mp4_path.parent
        ffmpeg_exe = get_ffmpeg_binary()

        # Deterministic subtle anti-duplicate mutation parameters per batch variation
        v_idx = abs(int(variation_seed)) if variation_seed is not None else 0
        speed_factor = [1.0, 1.02, 0.98, 1.03, 0.97][v_idx % 5] if variation_seed is not None else 1.0
        zoom_crop = [1.0, 1.025, 1.04, 1.015, 1.03][v_idx % 5] if variation_seed is not None else 1.0
        sat_shift = [1.0, 1.04, 0.97, 1.06, 1.02][v_idx % 5] if variation_seed is not None else 1.0
        bright_shift = [0.0, 0.015, -0.01, 0.02, 0.005][v_idx % 5] if variation_seed is not None else 0.0
        start_trim = [0.0, 0.25, 0.5, 0.15, 0.35][v_idx % 5] if variation_seed is not None else 0.0

        # 1. Build per-scene durations & master audio track
        durations: List[float] = []
        global_words: List[WordTiming] = []
        merged_audio_path = work_dir / "master_audio.m4a"

        if audio_mode == schemas.AudioMode.SPOKEN_ITALIAN_VOICEOVER and scene_audio_tracks:
            input_args: List[str] = []
            filter_inputs: List[str] = []
            cursor_t = 0.0
            for idx, tr in enumerate(scene_audio_tracks):
                input_args.extend(["-i", str(Path(tr.audio_path).resolve())])
                filter_inputs.append(f"[{idx}:a]")
                seg_dur = max(tr.duration_sec + 0.15, 2.5)
                durations.append(seg_dur)
                for w in tr.word_timings:
                    global_words.append(
                        WordTiming(
                            word=w.word,
                            start_sec=round(cursor_t + w.start_sec, 3),
                            end_sec=round(cursor_t + w.end_sec, 3),
                        )
                    )
                cursor_t += seg_dur

            filter_expr = f"{''.join(filter_inputs)}concat=n={len(scene_audio_tracks)}:v=0:a=1[outa]"
            audio_res = subprocess.run(
                [
                    ffmpeg_exe, "-y",
                    *input_args,
                    "-filter_complex", filter_expr,
                    "-map", "[outa]",
                    "-ar", "44100",
                    "-ac", "2",
                    "-c:a", "aac",
                    "-b:a", "160k",
                    str(merged_audio_path),
                ],
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
            )
            if audio_res.returncode != 0:
                raise RuntimeError(f"Errore concatenazione audio FFmpeg: {audio_res.stderr[-400:]}")
        else:
            # Clean silent/soft ambient stereo track so MP4 has valid AAC stream ready for TikTok in-app music
            durations = [float(s.duration_sec or 4.2) for s in slides]
            total_s = sum(durations)
            tmp_wav = work_dir / "_silent_bed.wav"
            self._write_clean_bed_wav(tmp_wav, total_s)
            subprocess.run(
                [
                    ffmpeg_exe, "-y",
                    "-i", str(tmp_wav),
                    "-c:a", "aac",
                    "-b:a", "128k",
                    str(merged_audio_path),
                ],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
            tmp_wav.unlink(missing_ok=True)
            cursor_t = 0.0
            for s, d in zip(slides, durations):
                global_words.append(WordTiming(word=s.text_headline, start_sec=cursor_t, end_sec=cursor_t + d))
                cursor_t += d

        master_srt_path = output_mp4_path.with_suffix(".srt")
        self._write_srt(global_words, master_srt_path)

        # 2. Open encoder process receiving 1080x1920 RGB24 frames at `fps`
        enc_cmd = [
            ffmpeg_exe, "-y",
            "-f", "rawvideo",
            "-vcodec", "rawvideo",
            "-pix_fmt", "rgb24",
            "-s", f"{CANVAS_W}x{CANVAS_H}",
            "-r", str(fps),
            "-i", "-",
            "-i", str(merged_audio_path),
            "-map", "0:v:0",
            "-map", "1:a:0",
            "-c:v", "libx264",
            "-preset", "veryfast",
            "-crf", "20",
            "-pix_fmt", "yuv420p",
            "-c:a", "copy",
            "-map_metadata", "-1",
            "-metadata", f"comment=tt_var_{v_idx}_{output_mp4_path.stem}",
            "-movflags", "+faststart",
            "-shortest",
            str(output_mp4_path),
        ]
        enc_proc = subprocess.Popen(
            enc_cmd,
            stdin=subprocess.PIPE,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.PIPE,
        )
        assert enc_proc.stdin is not None

        frame_byte_len = CANVAS_W * CANVAS_H * 3

        try:
            for s_idx, (frag_path, base_img_path, slide_cfg, seg_dur) in enumerate(
                zip(scene_video_fragments, base_scene_images, slides, durations)
            ):
                n_frames = max(int(round(seg_dur * fps)), 15)
                vertical_zone = "CENTER_MID" if slide_cfg.visual_type == "REAL_APP_CLIP" else "UPPER_HOOK"

                if frag_path is not None and Path(frag_path).exists():
                    # Decode real video fragment frames at 1080x1920 with subtle anti-duplicate mutation
                    scaled_w = int(round(CANVAS_W * zoom_crop / 2) * 2)
                    scaled_h = int(round(CANVAS_H * zoom_crop / 2) * 2)
                    pts_mult = round(1.0 / speed_factor, 4)
                    vf_chain = (
                        f"setpts={pts_mult}*PTS,"
                        f"scale={scaled_w}:{scaled_h}:force_original_aspect_ratio=increase,"
                        f"crop={CANVAS_W}:{CANVAS_H},"
                        f"eq=brightness={bright_shift}:saturation={sat_shift},"
                        f"fps={fps}"
                    )
                    dec_cmd = [
                        ffmpeg_exe,
                        "-stream_loop", "-1",
                    ]
                    if start_trim > 0.05 and s_idx == 0:
                        dec_cmd.extend(["-ss", f"{start_trim:.2f}"])
                    dec_cmd.extend([
                        "-i", str(frag_path),
                        "-t", f"{seg_dur:.2f}",
                        "-vf", vf_chain,
                        "-f", "rawvideo",
                        "-pix_fmt", "rgb24",
                        "-",
                    ])
                    dec_proc = subprocess.Popen(
                        dec_cmd,
                        stdout=subprocess.PIPE,
                        stderr=subprocess.DEVNULL,
                    )
                    assert dec_proc.stdout is not None
                    written = 0
                    while written < n_frames:
                        raw_buf = dec_proc.stdout.read(frame_byte_len)
                        if len(raw_buf) < frame_byte_len:
                            break
                        im = Image.frombytes("RGB", (CANVAS_W, CANVAS_H), raw_buf).convert("RGBA")
                        im = draw_tiktok_overlay_text(
                            canvas_rgba=im,
                            text=slide_cfg.text_headline,
                            text_style=slide_cfg.text_style,
                            vertical_zone=vertical_zone,
                            font_size=48,
                        )
                        enc_proc.stdin.write(im.convert("RGB").tobytes())
                        written += 1
                    dec_proc.stdout.close()
                    dec_proc.terminate()
                    dec_proc.wait(timeout=5)
                else:
                    # Smooth handheld camera motion over photorealistic keyframe
                    with Image.open(base_img_path) as raw_im:
                        loaded = ImageOps.fit(raw_im.convert("RGB"), (CANVAS_W, CANVAS_H), method=Image.Resampling.LANCZOS)
                    for f_i in range(n_frames):
                        prog = f_i / max(n_frames - 1, 1)
                        zoom = 1.0 + 0.05 * prog if s_idx % 2 == 0 else 1.05 - 0.05 * prog
                        zoomed = self._apply_ken_burns(loaded, zoom).convert("RGBA")
                        zoomed = draw_tiktok_overlay_text(
                            canvas_rgba=zoomed,
                            text=slide_cfg.text_headline,
                            text_style=slide_cfg.text_style,
                            vertical_zone=vertical_zone,
                            font_size=48,
                        )
                        enc_proc.stdin.write(zoomed.convert("RGB").tobytes())
        finally:
            enc_proc.stdin.close()

        stderr_bytes = enc_proc.stderr.read() if enc_proc.stderr else b""
        if enc_proc.stderr:
            enc_proc.stderr.close()
        enc_proc.wait(timeout=120)

        if enc_proc.returncode != 0 or not output_mp4_path.exists():
            err_msg = stderr_bytes.decode("utf-8", errors="ignore")[-500:]
            raise RuntimeError(f"FFmpeg rendering video fallito: {err_msg}")

        return output_mp4_path, merged_audio_path, master_srt_path

    def render_multiscene_video(
        self,
        base_scene_images: List[Path],
        slides: List[schemas.PlannedSlide],
        scene_audio_tracks: List[SynthesizedAudioTrack],
        output_mp4_path: Path,
        fps: int = 24
    ) -> Tuple[Path, Path, Path]:
        """Backwards-compatible wrapper delegating to `render_hybrid_multifragment_video`."""
        return self.render_hybrid_multifragment_video(
            scene_video_fragments=[None] * len(slides),
            base_scene_images=base_scene_images,
            slides=slides,
            output_mp4_path=output_mp4_path,
            audio_mode=schemas.AudioMode.SPOKEN_ITALIAN_VOICEOVER,
            scene_audio_tracks=scene_audio_tracks,
            fps=fps,
        )

    @staticmethod
    def _apply_ken_burns(img: Image.Image, zoom: float) -> Image.Image:
        if zoom <= 1.001:
            return img
        crop_w = int(CANVAS_W / zoom)
        crop_h = int(CANVAS_H / zoom)
        x1 = (CANVAS_W - crop_w) // 2
        y1 = (CANVAS_H - crop_h) // 2
        return img.crop((x1, y1, x1 + crop_w, y1 + crop_h)).resize((CANVAS_W, CANVAS_H), Image.Resampling.BILINEAR)

    @staticmethod
    def _write_clean_bed_wav(wav_path: Path, duration_sec: float, sample_rate: int = 44100) -> None:
        """Write near-silent clean stereo audio stream so iOS/TikTok players accept the AAC track."""
        n_samples = int(max(duration_sec, 1.0) * sample_rate)
        with wave.open(str(wav_path), "wb") as wf:
            wf.setnchannels(2)
            wf.setsampwidth(2)
            wf.setframerate(sample_rate)
            wf.writeframes(b"\x00\x00\x00\x00" * n_samples)

    @staticmethod
    def _write_srt(words: List[WordTiming], srt_path: Path) -> None:
        lines: List[str] = []
        for idx, w in enumerate(words, 1):
            s_ts = format_srt_timestamp(w.start_sec)
            e_ts = format_srt_timestamp(w.end_sec)
            lines.append(f"{idx}\n{s_ts} --> {e_ts}\n{w.word}\n")
        srt_path.write_text("\n".join(lines), encoding="utf-8")


video_editor = TikTokVideoEditor()
