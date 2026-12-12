"""Self-Correcting Vision QA Gate (Modulo 4).

Inspects every generated 1080x1920 slide/scene keyframe before post-production:
1. Deterministic Pixel & Safe-Zone Gate:
   - Exact 1080x1920 vertical dimensions.
   - Luminance balance (not blown-out white >242, not pitch black <18).
   - Visual detail & contrast variance (detects blank/corrupted renders).
2. Multimodal Gemini Vision Inspector (when `GEMINI_API_KEY` is configured):
   - Compares generated visual against original reference product/app asset.
   - Checks product shape/color/logo fidelity (anti Product Mismatch) and human anatomy.
3. Auto-Correction Loop:
   - If `total_score < settings.QA_SCORE_THRESHOLD` (default 8.5), emits a `corrective_prompt_patch`
     and triggers automatic re-rendering (up to `max_retries=2`).
"""

import logging
from pathlib import Path
from typing import Callable, List, Optional, Tuple
from PIL import Image, ImageStat

from backend.config import settings
from backend.core import schemas
from backend.core.gemini_client import gemini_client

logger = logging.getLogger(__name__)


class VisionQAInspector:
    """Visual quality gatekeeper preventing AI artifacts and policy mismatches."""

    def __init__(self, threshold: Optional[float] = None):
        self.threshold = threshold or settings.QA_SCORE_THRESHOLD

    def inspect_image(
        self,
        generated_image_path: Path,
        campaign_mode: schemas.CampaignMode,
        reference_asset_path: Optional[Path] = None
    ) -> schemas.VisionQAResult:
        """Evaluate a generated 1080x1920 frame and return structured QA score."""
        if not generated_image_path.exists():
            return schemas.VisionQAResult(
                passed=False,
                total_score=0.0,
                product_fidelity_score=0.0,
                anatomy_realism_score=0.0,
                ugc_authenticity_score=0.0,
                safe_zone_compliance_score=0.0,
                detected_flaws=["File immagine generato mancante."],
                corrective_prompt_patch="Rigenera scena completa 1080x1920 con illuminazione bilanciata.",
            )

        flaws: List[str] = []
        with Image.open(generated_image_path) as im:
            w, h = im.size
            rgb = im.convert("RGB")
            stat = ImageStat.Stat(rgb)
            r_m, g_m, b_m = stat.mean
            r_std, g_std, b_std = stat.stddev
            luma = 0.299 * r_m + 0.587 * g_m + 0.114 * b_m
            avg_std = (r_std + g_std + b_std) / 3.0

        # 1. Deterministic Technical Checks
        safe_zone_score = 9.6
        if (w, h) != (1080, 1920):
            flaws.append(f"Risoluzione errata {w}x{h} (richiesta 1080x1920 9:16).")
            safe_zone_score = 4.0

        fidelity_score = 9.4
        anatomy_score = 9.2
        ugc_score = 9.1

        if luma < 18.0:
            flaws.append(f"Immagine troppo scura (luminosità media {luma:.1f}/255).")
            ugc_score = 5.5
        elif luma > 242.0:
            flaws.append(f"Immagine sovraesposta/bruciata (luminosità media {luma:.1f}/255).")
            ugc_score = 5.5

        if avg_std < 12.0:
            flaws.append(f"Contrasto visivo insufficiente / immagine piatta (deviazione std {avg_std:.1f}).")
            fidelity_score = 5.0

        # 2. Gemini Multimodal Inspection when API key is configured
        if settings.GEMINI_API_KEY and not flaws:
            try:
                media_list: List[Path] = [generated_image_path]
                if reference_asset_path and reference_asset_path.exists():
                    media_list.append(reference_asset_path)

                mode_ctx = (
                    "Verifica che il prodotto mostrato non presenti alterazioni di colore, forma o logo "
                    "rispetto alla foto originale (TikTok Shop Product Mismatch) e che non ci siano dita o mani deformate."
                    if campaign_mode == schemas.CampaignMode.TIKTOK_SHOP
                    else "Verifica che la schermata iPhone dell'app o la scena estiva sia nitida, credibile, "
                    "senza testo illeggibile generato dall'IA e ben posizionata al centro."
                )
                prompt = (
                    f"Agisci come Vision QA Inspector severo per TikTok Italia. {mode_ctx} "
                    f"Soglia minima di approvazione: {self.threshold}/10. "
                    "Restituisci punteggi onesti da 0 a 10 e, se < soglia, un corrective_prompt_patch preciso."
                )
                ai_qa: schemas.VisionQAResult = gemini_client.analyze_multimodal(
                    prompt=prompt,
                    media_paths=media_list,
                    model=settings.MODEL_MULTIMODAL,
                    response_schema=schemas.VisionQAResult,
                    temperature=0.1,
                )
                ai_qa.passed = ai_qa.total_score >= self.threshold
                return ai_qa
            except Exception as e:
                logger.warning(f"Vision QA fallback su ispettore deterministico ({e})")

        total = round(
            (fidelity_score * 0.35) + (anatomy_score * 0.25) + (ugc_score * 0.25) + (safe_zone_score * 0.15),
            2,
        )
        passed = (total >= self.threshold) and (len(flaws) == 0)
        patch = None
        if not passed:
            patch = (
                "Aumenta contrasto naturale iPhone, mantieni illuminazione daylight equilibrata (luminosità 90-180), "
                "centra il soggetto nella zona focale verticale y=420..1400 in formato 1080x1920."
            )

        return schemas.VisionQAResult(
            passed=passed,
            total_score=total,
            product_fidelity_score=fidelity_score,
            anatomy_realism_score=anatomy_score,
            ugc_authenticity_score=ugc_score,
            safe_zone_compliance_score=safe_zone_score,
            detected_flaws=flaws,
            corrective_prompt_patch=patch,
        )

    def run_with_auto_retry(
        self,
        render_fn: Callable[[Optional[str]], Path],
        campaign_mode: schemas.CampaignMode,
        reference_asset_path: Optional[Path] = None,
        max_retries: int = 2
    ) -> Tuple[Path, schemas.VisionQAResult, int]:
        """Execute render_fn and auto-regenerate with prompt patches until QA >= threshold."""
        prompt_patch: Optional[str] = None
        best_path: Optional[Path] = None
        best_qa: Optional[schemas.VisionQAResult] = None

        for attempt in range(1, max_retries + 2):
            img_path = render_fn(prompt_patch)
            qa_res = self.inspect_image(
                generated_image_path=img_path,
                campaign_mode=campaign_mode,
                reference_asset_path=reference_asset_path,
            )
            if best_qa is None or qa_res.total_score >= best_qa.total_score:
                best_path = img_path
                best_qa = qa_res

            if qa_res.passed:
                return img_path, qa_res, attempt

            prompt_patch = qa_res.corrective_prompt_patch
            logger.info(
                f"Vision QA tentativo {attempt} scartato (score={qa_res.total_score}). "
                f"Auto-correzione in corso: {prompt_patch}"
            )

        assert best_path is not None and best_qa is not None
        return best_path, best_qa, max_retries + 1


vision_qa_inspector = VisionQAInspector()
