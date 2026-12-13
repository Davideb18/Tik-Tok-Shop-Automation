"""Pluggable Multi-Fragment Video Provider Adapter (Modulo 4).

Generates or retrieves 4-5 second 9:16 photorealistic video fragments per scene:
1. `REAL_APP_CLIP`: Uses real 1080x1920 @ 30fps screen/hook clips mined from `VIDEO CAP CUT/Glowy`.
2. `google_veo`: Calls Google Veo 3.1 (`client.models.generate_videos`) Image-to-Video
   starting from the Vision-QA-validated Nano Banana Pro keyframe.
3. `higgsfield` / `fal_kling`: REST webhook adapter for Higgsfield / Kling Image-to-Video
   (locked character identity & ultra-stable hand-holding-iPhone motion).
"""

import logging
import shutil
import time
from pathlib import Path
from typing import Optional
import requests

from backend.config import settings
from backend.core import schemas
from backend.core.gemini_client import gemini_client

logger = logging.getLogger(__name__)


class VideoFragmentAdapter:
    """Resolves each planned scene into an authentic 9:16 .mp4 video fragment."""

    def obtain_scene_fragment(
        self,
        slide: schemas.PlannedSlide,
        validated_keyframe_path: Path,
        output_fragment_path: Path
    ) -> Optional[Path]:
        """Return a 9:16 .mp4 fragment if a video provider or real clip is available, else None."""
        output_fragment_path = Path(output_fragment_path)
        output_fragment_path.parent.mkdir(parents=True, exist_ok=True)

        provider = (settings.VIDEO_PROVIDER or "auto").lower()
        motion_prompt = slide.motion_prompt or slide.ugc_prompt

        # 1. Explicit REAL_APP_CLIP (or `real_clips` provider) when real video clip exists on disk
        if slide.real_video_clip_path and Path(slide.real_video_clip_path).exists():
            if slide.visual_type == "REAL_APP_CLIP" or provider == "real_clips" or not settings.GEMINI_API_KEY:
                shutil.copy2(slide.real_video_clip_path, output_fragment_path)
                return output_fragment_path

        # 2. Optional Higgsfield API Provider (if configured in .env)
        if provider in ["higgsfield", "auto"] and settings.HIGGSFIELD_API_KEY:
            hf_clip = self._try_higgsfield_i2v(
                keyframe_path=validated_keyframe_path,
                motion_prompt=motion_prompt,
                output_path=output_fragment_path,
            )
            if hf_clip is not None:
                return hf_clip

        # 3. Google Veo 3.1 Image-to-Video (when GEMINI_API_KEY is configured)
        if provider in ["google_veo", "auto"] and settings.GEMINI_API_KEY:
            try:
                return gemini_client.generate_video_clip(
                    prompt=motion_prompt,
                    output_mp4_path=output_fragment_path,
                    start_image_path=validated_keyframe_path,
                    model=settings.MODEL_VIDEO_GEN,
                    aspect_ratio="9:16",
                )
            except Exception as e:
                logger.warning(f"Veo 3.1 non attivo su questa chiave o quota esaurita, uso fallback ({e})")
                if slide.real_video_clip_path and Path(slide.real_video_clip_path).exists():
                    shutil.copy2(slide.real_video_clip_path, output_fragment_path)
                    return output_fragment_path

        return None

    @staticmethod
    def _try_higgsfield_i2v(
        keyframe_path: Path,
        motion_prompt: str,
        output_path: Path
    ) -> Optional[Path]:
        """Submit Image-to-Video job to Higgsfield REST endpoint when key is present."""
        try:
            headers = {"Authorization": f"Bearer {settings.HIGGSFIELD_API_KEY}"}
            with open(keyframe_path, "rb") as img_fp:
                resp = requests.post(
                    settings.HIGGSFIELD_API_URL,
                    headers=headers,
                    data={"prompt": motion_prompt, "aspect_ratio": "9:16"},
                    files={"image": (keyframe_path.name, img_fp, "image/jpeg")},
                    timeout=30,
                )
            if resp.status_code not in [200, 201, 202]:
                logger.warning(f"Higgsfield HTTP {resp.status_code}: {resp.text[:200]}")
                return None

            payload = resp.json()
            video_url = payload.get("video_url")
            job_url = payload.get("status_url")

            # Poll async job if needed
            polls = 0
            while not video_url and job_url and polls < 30:
                time.sleep(5)
                polls += 1
                st = requests.get(job_url, headers=headers, timeout=15).json()
                if st.get("status") == "succeeded":
                    video_url = st.get("video_url")
                    break
                if st.get("status") == "failed":
                    return None

            if video_url:
                v_resp = requests.get(video_url, timeout=45)
                if v_resp.status_code == 200:
                    output_path.write_bytes(v_resp.content)
                    return output_path
        except Exception as e:
            logger.warning(f"Higgsfield adapter skip: {e}")
        return None


video_fragment_adapter = VideoFragmentAdapter()
