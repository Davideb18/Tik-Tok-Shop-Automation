"""Local App Project Ingestor for App Store / Mobile App Organic TikTok Marketing.

Scans an iOS / Expo / React Native project folder (e.g. SunTanApp / GlowRay),
extracts app metadata, UV/tanning or core features, brand palette, and real visual
assets (icons, characters, vertical promo artwork), and registers the app in SQLite
ready for automated TikTok Carousel & UGC Demo Video generation.
"""

import json
import re
import shutil
import uuid
from pathlib import Path
from typing import Any, Dict, List, Optional

from backend.config import settings
from backend.core import schemas
from backend.core.database import save_product


class AppProjectIngestor:
    """Ingests mobile app projects or manual App Store metadata into the platform."""

    def ingest_local_project(
        self,
        project_dir: Path,
        estimated_ltv_eur: float = 4.99,
        custom_app_store_url: Optional[str] = None
    ) -> schemas.Product:
        """Analyze a local mobile app repository and register it as an APPROVED digital target."""
        project_dir = Path(project_dir).resolve()
        if not project_dir.exists() or not project_dir.is_dir():
            raise FileNotFoundError(f"Cartella progetto app non trovata: {project_dir}")

        app_name = project_dir.name
        slug = project_dir.name.lower()
        bundle_id = None
        brand_colors: List[str] = ["#FFDE00", "#FB693D", "#FF0000"]
        features: List[str] = []
        pain_points: List[str] = []
        tagline = f"{app_name} - Smart Mobile App"

        # 1. Parse app.json (Expo / React Native) if present
        app_json_path = project_dir / "app.json"
        if app_json_path.exists():
            try:
                raw_app = json.loads(app_json_path.read_text(encoding="utf-8"))
                expo_cfg = raw_app.get("expo", raw_app)
                app_name = expo_cfg.get("name") or app_name
                slug = expo_cfg.get("slug") or slug
                bundle_id = expo_cfg.get("ios", {}).get("bundleIdentifier")
            except Exception:
                pass

        # 2. Parse README.md for features, formulas, colors, and value proposition
        readme_path = project_dir / "README.md"
        readme_text = ""
        if readme_path.exists():
            try:
                readme_text = readme_path.read_text(encoding="utf-8", errors="ignore")
                hex_matches = re.findall(r"#[0-9A-Fa-f]{6}", readme_text)
                if hex_matches:
                    seen = []
                    for h in hex_matches:
                        hu = h.upper()
                        if hu not in seen:
                            seen.append(hu)
                    brand_colors = seen[:5]
            except Exception:
                pass

        # 3. Inspect screens/components to detect domain capabilities
        component_names: List[str] = []
        comp_dir = project_dir / "components"
        if comp_dir.exists():
            component_names = [p.stem for p in comp_dir.glob("*.tsx")]

        corpus = f"{app_name} {readme_text} {' '.join(component_names)}".lower()
        if any(k in corpus for k in ["tan", "uv", "glow", "sunscreen", "fitzpatrick"]):
            category = "MOBILE_APP_TANNING"
            tagline = (
                f"{app_name}: Smart UV Tanning Coach che calcola il tempo esatto al sole "
                "in base a UV reale e fototipo, ti avvisa quando girarti e traccia l'abbronzatura."
            )
            features = [
                "Indice UV in tempo reale nella tua posizione esatta",
                "Smart Timer 50/50 Fronte/Retro con avviso vocale quando girarsi (FLIP)",
                "Calcolo scientifico tempi sicuri per fototipo Fitzpatrick + SPF",
                "AI Tan Scanner per tracciare i progressi dell'abbronzatura senza scottature",
                "Sessioni di gruppo con amici e condivisione recap nelle storie"
            ]
            pain_points = [
                "Stare ore al sole e diventare rossi/scottati invece che dorati",
                "Abbronzarsi solo davanti dimenticandosi di girarsi al momento giusto",
                "Non sapere quando l'indice UV è perfetto per prendere colore velocemente"
            ]
        else:
            category = "MOBILE_APP_GENERAL"
            features = [f" Modulo {c}" for c in component_names[:5]] or ["Esperienza mobile iOS/Android nativa"]
            pain_points = ["Risolvere un problema quotidiano in pochi tap dallo smartphone"]

        # 4. Extract REAL app UI & beach captures from CapCut Glowy library (NO cartoon assets!)
        from backend.modules.m5_post_production.capcut_clip_library import capcut_clip_library

        target_asset_dir = settings.PRODUCTS_DIR / f"app_{slug}_{uuid.uuid4().hex[:6]}"
        target_asset_dir.mkdir(parents=True, exist_ok=True)

        copied_assets: List[str] = []
        icon_saved_path: Optional[str] = None

        icon_src = project_dir / "assets/images/icona.png"
        if icon_src.exists():
            dst_ic = target_asset_dir / "icona.png"
            shutil.copy2(icon_src, dst_ic)
            icon_saved_path = str(dst_ic)

        mined = capcut_clip_library.ensure_glowray_reference_assets()
        for ui_frame in mined.get("ui_frames", []):
            p = Path(ui_frame)
            if p.exists():
                dst = target_asset_dir / p.name
                shutil.copy2(p, dst)
                copied_assets.append(str(dst))

        app_meta = schemas.AppProjectMetadata(
            app_name=app_name,
            slug=slug,
            bundle_id=bundle_id,
            tagline=tagline,
            core_features=features,
            pain_points_solved=pain_points,
            brand_colors=brand_colors,
            icon_path=icon_saved_path,
            visual_asset_paths=copied_assets,
        )

        # Math for user's own app (100% margin on subscription/LTV)
        net_profit = round(max(estimated_ltv_eur, 1.99), 2)
        target_conversions = max(1, int(round(settings.MONTHLY_INCOME_GOAL_EUR / net_profit)))
        est_views = int(target_conversions / 0.0015)

        prod_id = str(uuid.uuid4())
        verdict_text = (
            f"APPROVATO (APP PROPRIETARIA '{app_name}'): Margine 100% su LTV stimato di {net_profit:.2f}€. "
            f"Fattibilità Visiva 9.8/10: UI iOS nativa + estetica estiva/abbronzatura ad altissima viralità "
            f"organica su TikTok Italia (Caroselli '3 errori sotto il sole' + Video POV con demo schermo iPhone)."
        )

        record = {
            "id": prod_id,
            "source_type": schemas.SourceType.LOCAL_APP_PROJECT.value,
            "product_name": f"{app_name} (iOS Tanning & UV Coach App)" if "TANNING" in category else app_name,
            "category": category,
            "shop_url": custom_app_store_url or f"https://apps.apple.com/app/{slug}",
            "price_eur": net_profit,
            "commission_pct": 100.0,
            "net_profit_per_sale": net_profit,
            "target_sales_for_100eur": target_conversions,
            "est_views_needed": est_views,
            "ai_feasibility_score": 9.8,
            "feasibility_category": schemas.FeasibilityCategory.DIGITAL_APP.value,
            "status": schemas.ProductStatus.APPROVED.value,
            "verdict_explanation": verdict_text,
            "product_image_paths": copied_assets,
            "raw_metadata_json": {
                "campaign_mode": schemas.CampaignMode.APP_PROMO.value,
                "app_metadata": app_meta.model_dump(),
            },
        }
        save_product(record)

        return schemas.Product(
            id=prod_id,
            source_type=schemas.SourceType.LOCAL_APP_PROJECT,
            product_name=record["product_name"],
            category=category,
            shop_url=record["shop_url"],
            price_eur=net_profit,
            commission_pct=100.0,
            net_profit_per_sale=net_profit,
            target_sales_for_100eur=target_conversions,
            est_views_needed=est_views,
            ai_feasibility_score=9.8,
            feasibility_category=schemas.FeasibilityCategory.DIGITAL_APP,
            status=schemas.ProductStatus.APPROVED,
            verdict_explanation=verdict_text,
            product_image_paths=copied_assets,
            raw_metadata_json=record["raw_metadata_json"],
        )


app_project_ingestor = AppProjectIngestor()
