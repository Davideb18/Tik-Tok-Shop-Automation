"""Photorealistic UGC Visual Composer (Nano Banana 2 / Pro + Real Frames).

STRICT QUALITY MANDATE (ZERO FAKE GRAPHICS):
- Purged 100%: NO Pillow-drawn vector iPhones, NO 2D cartoon `analyze.png`, NO fake silhouettes.
- Primary Path (Live AI Key): Calls `gemini_client.generate_image_with_references` (`gemini-3-pro-image`
  or `gemini-3.1-flash-image` — Nano Banana family), passing the REAL product photo (Virtual Try-On)
  or REAL GlowRay UI screenshot (creator holding iPhone touching the exact GlowRay screen!).
- Real Asset Path (No API Key yet, but real video/photo frames exist on disk): Uses real photographic
  frames from `capcut_clip_library` or real uploaded product photography.
"""

import logging
from pathlib import Path
from typing import Any, Dict, List, Optional
from PIL import Image, ImageFont, ImageOps

from backend.config import settings
from backend.core import schemas
from backend.core.gemini_client import gemini_client

logger = logging.getLogger(__name__)

CANVAS_W = 1080
CANVAS_H = 1920


def load_system_font(size: int, bold: bool = True) -> ImageFont.FreeTypeFont:
    """Load clean macOS / system sans-serif font."""
    candidates = (
        [
            "/System/Library/Fonts/Supplemental/Arial Rounded Bold.ttf",
            "/System/Library/Fonts/Supplemental/Arial Bold.ttf",
            "/System/Library/Fonts/HelveticaNeue.ttc",
        ]
        if bold
        else [
            "/System/Library/Fonts/Supplemental/Arial.ttf",
            "/System/Library/Fonts/HelveticaNeue.ttc",
        ]
    )
    for path in candidates:
        if Path(path).exists():
            try:
                return ImageFont.truetype(path, size=size)
            except Exception:
                continue
    return ImageFont.load_default()


class VisualComposerEngine:
    """Generates 100% photorealistic 1080x1920 UGC frames via Nano Banana Pro or real captures."""

    def compose_slide_visual(
        self,
        slide: schemas.PlannedSlide,
        product: Dict[str, Any],
        campaign_mode: schemas.CampaignMode,
        output_path: Path,
        prompt_override: Optional[str] = None
    ) -> Path:
        """Produce a clean 1080x1920 photorealistic keyframe without any fake drawn UI."""
        output_path = Path(output_path)
        output_path.parent.mkdir(parents=True, exist_ok=True)

        prompt = prompt_override or slide.ugc_prompt

        # Collect valid non-cartoon reference images
        ref_candidates: List[Path] = []
        if slide.reference_image_path and Path(slide.reference_image_path).exists():
            ref_candidates.append(Path(slide.reference_image_path))

        for p_str in (product.get("product_image_paths") or []):
            p = Path(p_str)
            if p.exists() and not any(bad in p.name.lower() for bad in ["analyze.png", "girl.png", "shared.png", "icona.png", "logo.png"]):
                if p not in ref_candidates:
                    ref_candidates.append(p)

        # Also include any fresh user-dropped photos from Drop-Zone (0€ Gemini Pro Web / iPhone)
        drop_bucket = (
            settings.DROP_ZONE_DIR / "product_photos"
            if campaign_mode == schemas.CampaignMode.TIKTOK_SHOP
            else settings.DROP_ZONE_DIR / "hooks"
        )
        if drop_bucket.exists():
            for dp in sorted(drop_bucket.iterdir()):
                if dp.suffix.lower() in {".jpg", ".jpeg", ".png", ".webp"} and dp not in ref_candidates:
                    ref_candidates.append(dp)

        # 1. LIVE PHOTOREALISTIC GENERATION VIA NANO BANANA PRO / 2 (auto-falls back on Free Tier 429!)
        if settings.GEMINI_API_KEY and slide.visual_type != "REAL_APP_CLIP":
            try:
                photoreal_prompt = self._build_nano_banana_prompt(
                    base_prompt=prompt,
                    slide=slide,
                    campaign_mode=campaign_mode,
                    has_reference=bool(ref_candidates),
                )
                generated = gemini_client.generate_image_with_references(
                    prompt=photoreal_prompt,
                    output_path=output_path,
                    reference_images=ref_candidates[:2] if ref_candidates else None,
                    model=settings.MODEL_IMAGE_PRO if ref_candidates else settings.MODEL_IMAGE_GEN,
                    aspect_ratio="9:16",
                )
                with Image.open(generated) as im:
                    fitted = ImageOps.fit(im.convert("RGB"), (CANVAS_W, CANVAS_H), method=Image.Resampling.LANCZOS)
                    fitted.save(output_path, format="JPEG", quality=95)
                return output_path
            except Exception as e:
                logger.info(
                    f"Nano Banana API non attiva su piano gratuito ({type(e).__name__}), "
                    "uso fotogrammi reali / Drop-Zone a 0€."
                )

        # 2. REAL PHOTOGRAPHIC FRAME EXTRACTION (Drop-Zone, real GlowRay captures, or real product photo)
        if ref_candidates:
            chosen = ref_candidates[(slide.slide_number - 1) % len(ref_candidates)]
            with Image.open(chosen) as im:
                fitted = ImageOps.fit(im.convert("RGB"), (CANVAS_W, CANVAS_H), method=Image.Resampling.LANCZOS)
                fitted.save(output_path, format="JPEG", quality=95)
            return output_path

        # 3. Only if explicitly running automated unit tests without API key or real media
        if settings.ALLOW_SYNTHETIC_TEST_FALLBACK:
            plate = Image.new("RGB", (CANVAS_W, CANVAS_H), (148, 138, 128))
            plate.save(output_path, format="JPEG", quality=92)
            return output_path

        raise RuntimeError(
            "Impossibile generare immagine fotorealistica: GEMINI_API_KEY non ancora inserita in .env "
            "e nessun fotogramma fotografico reale disponibile per questa scena."
        )

    @staticmethod
    def _build_nano_banana_prompt(
        base_prompt: str,
        slide: schemas.PlannedSlide,
        campaign_mode: schemas.CampaignMode,
        has_reference: bool
    ) -> str:
        """Craft anti-AI raw iPhone 15 camera prompt locking reference product/app geometry."""
        vtype = (slide.visual_type or "UGC_SCENE").upper()

        if campaign_mode == schemas.CampaignMode.APP_PROMO and has_reference and vtype == "HANDHELD_APP_PHONE":
            return (
                f"{base_prompt}. "
                "CRITICAL REFERENCE INSTRUCTION: The person is naturally holding a sleek modern iPhone in their hand "
                "angled slightly toward the camera so the screen is clearly visible, and their thumb is touching the screen. "
                "Display the EXACT app interface from the provided reference image on the iPhone screen with sharp, "
                "undistorted UI layout and colors. Raw unedited iPhone 15 Pro candid footage aesthetic, natural sunlight, "
                "authentic skin texture with natural pores, realistic 5-finger hand anatomy, zero AI gloss, no overlaid text."
            )

        if campaign_mode == schemas.CampaignMode.TIKTOK_SHOP and has_reference:
            return (
                f"{base_prompt}. "
                "CRITICAL VIRTUAL TRY-ON / PRODUCT LOCK INSTRUCTION: Feature the EXACT physical product from the "
                "reference image with 100% identical color, fabric weave, cut, seams, pockets, and details. "
                "Do NOT invent extra zippers, logos, or graphics. Shot on iPhone 15 in a real lived-in Italian room "
                "or gym mirror with natural daylight, slight smartphone sensor grain, authentic candid posture, no overlaid text."
            )

        return (
            f"{base_prompt}. "
            "Raw unedited vertical 9:16 iPhone 15 camera capture, natural ambient light, realistic human skin texture, "
            "authentic handheld framing, zero studio lighting, zero cartoon/CGI look, no text or watermarks."
        )


visual_composer = VisualComposerEngine()
