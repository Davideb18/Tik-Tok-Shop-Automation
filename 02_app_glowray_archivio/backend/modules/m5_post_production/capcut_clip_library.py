"""Real Raw Screen Recording & CapCut Library Miner (`/Users/davide/Downloads` & `VIDEO CAP CUT/Glowy`).

Prioritizes 100% CLEAN, UN-CAPTIONED raw iOS `ScreenRecording_*.MP4` and `Glowly.mov` files
in `/Users/davide/Downloads/` so there is ZERO old burned-in text overlap when overlaying fresh
Italian/international TikTok stroke copy or passing UI references to Nano Banana Pro!
Never modifies any original file!
"""

import logging
import subprocess
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from backend.config import settings
from backend.modules.m5_post_production.tts_engine import get_ffmpeg_binary

logger = logging.getLogger(__name__)


class CapCutClipLibrary:
    """Extracts clean un-captioned GlowRay UI frames & 1080x1920@30fps video clips."""

    def __init__(self, source_dir: Optional[Path] = None, downloads_dir: Optional[Path] = None):
        self.source_dir = Path(source_dir or settings.CAPCUT_GLOWY_DIR)
        self.downloads_dir = Path(downloads_dir or Path("/Users/davide/Downloads"))
        self.clips_out_dir = settings.APP_CLIPS_DIR / "glowray"
        self.ui_refs_dir = self.clips_out_dir / "ui_reference_frames"
        self.clips_out_dir.mkdir(parents=True, exist_ok=True)
        self.ui_refs_dir.mkdir(parents=True, exist_ok=True)

    def ensure_glowray_reference_assets(self) -> Dict[str, List[str]]:
        """Extract clean un-captioned GlowRay UI frames & trimmed video clips (0€ local goldmine)."""
        ffmpeg = get_ffmpeg_binary()
        ui_frames: List[str] = []
        video_clips: List[str] = []

        # Locate clean raw recordings in Downloads + clean hook in Glowy/112.mp4
        sr_main = self.downloads_dir / "ScreenRecording_08-19-2026 15-39-42_1.MP4"
        sr_aug24 = self.downloads_dir / "ScreenRecording_08-24-2026 09-31-07_1.MP4"
        sr_appstore = self.downloads_dir / "ScreenRecording_08-25-2026 08-58-11_1.MP4"
        sr_promo = self.downloads_dir / "Glowray UV Tracker & Tanning (Latest iOS Version).mp4"
        raw_beach_mov = self.downloads_dir / "Glowly.mov"
        raw_img_mov = self.downloads_dir / "IMG_0881.MOV"
        hook_112 = self.source_dir / "112.mp4"

        hook_src = hook_112 if hook_112.exists() else (raw_beach_mov if raw_beach_mov.exists() else None)
        ui_src = sr_main if sr_main.exists() else (sr_promo if sr_promo.exists() else hook_src)
        cta_src = sr_appstore if sr_appstore.exists() else ui_src

        if not ui_src:
            return {"ui_frames": [], "video_clips": []}

        # 1. Extract 100% clean, zero-text reference images
        frame_jobs: List[Tuple[Path, str, str]] = []
        if hook_src:
            frame_jobs.append((hook_src, "1.2", "glowray_real_beach_hook.jpg"))
        if raw_beach_mov.exists():
            frame_jobs.append((raw_beach_mov, "2.5", "glowray_real_beach_towel.jpg"))
        if sr_main.exists():
            frame_jobs.extend([
                (sr_main, "20.0", "glowray_ui_sun_coach.jpg"),
                (sr_main, "55.0", "glowray_ui_community.jpg"),
                (sr_main, "95.0", "glowray_ui_suntan_map.jpg"),
            ])
        if cta_src:
            frame_jobs.append((cta_src, "4.0", "glowray_ui_timer_flip.jpg"))

        for src_vid, ts, out_name in frame_jobs:
            dst_img = self.ui_refs_dir / out_name
            if not dst_img.exists():
                subprocess.run(
                    [
                        ffmpeg, "-y",
                        "-ss", ts,
                        "-i", str(src_vid),
                        "-frames:v", "1",
                        "-vf", "scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920",
                        "-q:v", "2",
                        str(dst_img),
                    ],
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                )
            if dst_img.exists() and dst_img.stat().st_size > 10_000:
                ui_frames.append(str(dst_img))

        # 2. Extract 100% clean, zero-text 1080x1920 @ 30fps video fragments for combinatorial batching
        clip_jobs: List[Tuple[Path, str, str, str]] = []
        if hook_src:
            clip_jobs.append((hook_src, "0.2", "4.2", "clip_hook_beach_girl.mp4"))
        if raw_beach_mov.exists():
            clip_jobs.append((raw_beach_mov, "1.0", "4.2", "clip_hook_sunbathing_raw.mp4"))
            clip_jobs.append((raw_beach_mov, "6.0", "4.2", "clip_hook_sunbathing_alt.mp4"))
        if raw_img_mov.exists():
            clip_jobs.append((raw_img_mov, "0.5", "4.2", "clip_hook_summer_lifestyle.mp4"))
        if sr_main.exists():
            clip_jobs.extend([
                (sr_main, "17.5", "4.6", "clip_app_sun_coach.mp4"),
                (sr_main, "92.0", "4.6", "clip_app_suntan_map.mp4"),
                (sr_main, "52.0", "4.6", "clip_app_timer_flip.mp4"),
                (sr_main, "130.0", "4.6", "clip_app_skin_stats.mp4"),
            ])
        if sr_aug24.exists():
            clip_jobs.append((sr_aug24, "5.0", "4.6", "clip_app_live_uv_session.mp4"))
        if sr_appstore.exists():
            clip_jobs.append((sr_appstore, "3.0", "4.5", "clip_app_appstore_cta.mp4"))
        elif cta_src:
            clip_jobs.append((cta_src, "8.5", "4.5", "clip_app_timer_flip.mp4"))

        for src_vid, start_s, dur_s, clip_name in clip_jobs:
            dst_clip = self.clips_out_dir / clip_name
            if not dst_clip.exists():
                subprocess.run(
                    [
                        ffmpeg, "-y",
                        "-ss", start_s,
                        "-t", dur_s,
                        "-i", str(src_vid),
                        "-vf", "scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,fps=30",
                        "-c:v", "libx264",
                        "-preset", "veryfast",
                        "-crf", "20",
                        "-pix_fmt", "yuv420p",
                        "-an",
                        str(dst_clip),
                    ],
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                )
            if dst_clip.exists() and dst_clip.stat().st_size > 30_000:
                video_clips.append(str(dst_clip))

        return {"ui_frames": ui_frames, "video_clips": video_clips}

    def list_available_media_pool(self) -> Dict[str, List[Dict[str, str]]]:
        """List all mined GlowRay clips + user Drop-Zone hooks/app clips/product photos (0€)."""
        self.ensure_glowray_reference_assets()

        def _scan(folder: Path, exts: set) -> List[Dict[str, str]]:
            if not folder.exists():
                return []
            items: List[Dict[str, str]] = []
            for p in sorted(folder.iterdir()):
                if p.is_file() and p.suffix.lower() in exts and not p.name.startswith("."):
                    items.append({
                        "name": p.name,
                        "path": str(p),
                        "size_kb": str(round(p.stat().st_size / 1024, 1)),
                    })
            return items

        vid_exts = {".mp4", ".mov", ".m4v"}
        img_exts = {".jpg", ".jpeg", ".png", ".webp"}

        mined_clips = _scan(self.clips_out_dir, vid_exts)
        mined_hooks = [c for c in mined_clips if "hook" in c["name"].lower()]
        mined_app = [c for c in mined_clips if "hook" not in c["name"].lower()]

        drop_hooks = _scan(settings.DROP_ZONE_DIR / "hooks", vid_exts | img_exts)
        drop_app = _scan(settings.DROP_ZONE_DIR / "app_clips", vid_exts | img_exts)
        drop_products = _scan(settings.DROP_ZONE_DIR / "product_photos", img_exts | vid_exts)
        ui_frames = _scan(self.ui_refs_dir, img_exts)

        # Also surface clean aesthetic summer/beauty Klickpin clips from Downloads (read-only!)
        klickpin_hooks: List[Dict[str, str]] = []
        if self.downloads_dir.exists():
            for p in sorted(self.downloads_dir.iterdir()):
                low = p.name.lower()
                if p.is_file() and p.suffix.lower() == ".mp4" and ("klickpin" in low or "pin-" in low):
                    if any(k in low for k in ["summer", "beauty", "self-care", "morning", "habit", "flower", "beach", "curly", "streetwear"]):
                        klickpin_hooks.append({
                            "name": p.name[:55],
                            "path": str(p),
                            "size_kb": str(round(p.stat().st_size / 1024, 1)),
                        })

        return {
            "hook_clips": drop_hooks + mined_hooks + klickpin_hooks[:12],
            "app_clips": drop_app + mined_app,
            "product_photos": drop_products,
            "ui_frames": ui_frames,
            "drop_zone": {
                "hooks": drop_hooks,
                "app_clips": drop_app,
                "product_photos": drop_products,
            },
        }


capcut_clip_library = CapCutClipLibrary()
