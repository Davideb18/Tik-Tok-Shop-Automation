"""Product & App Truth Sheet Builder (Inspired by awesome-ai-video-workflows & ClipForge).

Constructs a strict visual & psychological specification BEFORE any AI generation runs,
locking exact product features, real UI screenshots, target audience psychology,
and forbidden AI hallucinations.
"""

from pathlib import Path
from typing import Any, Dict, List

from backend.core import schemas
from backend.modules.m5_post_production.capcut_clip_library import capcut_clip_library


class TruthSheetBuilder:
    """Compiles immutable truth constraints for products and mobile apps."""

    def build_truth_sheet(self, product: Dict[str, Any]) -> schemas.ProductTruthSheet:
        raw_meta = product.get("raw_metadata_json") or {}
        is_app = (
            product.get("feasibility_category") == schemas.FeasibilityCategory.DIGITAL_APP.value
            or raw_meta.get("campaign_mode") == schemas.CampaignMode.APP_PROMO.value
            or "MOBILE_APP" in (product.get("category") or "")
        )

        if is_app:
            assets = capcut_clip_library.ensure_glowray_reference_assets()
            ui_refs = [
                p for p in assets["ui_frames"]
                if "icona" not in Path(p).name.lower() and "analyze" not in Path(p).name.lower()
            ]
            app_meta = raw_meta.get("app_metadata") or {}
            app_name = app_meta.get("app_name") or "GlowRay"

            return schemas.ProductTruthSheet(
                product_id=product["id"],
                campaign_mode=schemas.CampaignMode.APP_PROMO,
                canonical_name=app_name,
                visual_invariants=[
                    f"Interfaccia reale di {app_name} con gradiente caldo giallo-arancio-rosso (#FFDE00 -> #FB693D -> #FF0000)",
                    "Anello Timer circolare luminoso con minuti esatti e fasi FRONT SIDE / FLIP POSITION / BACK SIDE",
                    "Card scura Sun Coach con Skin Type, Current UV e pulsante bianco START SESSION",
                    "Estetica iPhone reale alla luce del sole estiva (zero avatar cartoon, zero grafica finta)",
                ],
                forbidden_hallucinations=[
                    "MAI usare illustrazioni 2D o volti stile fumetto/cartoon",
                    "MAI disegnare finti telefoni vettoriali piatti",
                    "MAI scrivere testo storpiato o illeggibile sullo schermo dello smartphone",
                    "MAI aggiungere contatori slide tipo '1/6 ->' o riquadri stile PowerPoint",
                ],
                target_persona=(
                    "Ragazze e ragazzi 18-30 anni (Italia / internazionale) al mare o in piscina che vogliono "
                    "abbronzarsi velocemente senza scottarsi, sfidare le amiche in classifica e tracciare il glow"
                ),
                emotional_triggers=[
                    "Paura di fare 4 ore di sole e diventare bordeaux spellandosi dopo due giorni",
                    "Soddisfazione del timer vocale che ti avvisa esattamente quando girarti",
                    "Curiosità social nel vedere dove si stanno abbronzando gli amici sulla SunTan Map",
                ],
                reference_image_paths=ui_refs,
                real_video_clip_paths=assets["video_clips"],
            )

        # Physical TikTok Shop Product Truth Sheet
        prod_imgs = [
            p for p in (product.get("product_image_paths") or [])
            if Path(p).exists() and "analyze" not in Path(p).name.lower()
        ]
        cat = (product.get("category") or "GENERAL").upper()
        if any(k in cat for k in ["GYM", "HOODIE", "CLOTHING", "WEARABLE"]):
            persona = "Ragazzi e ragazze 18-34 anni attenti al fit (boxy/oversized/gym), stufi di capi leggeri che sembrano sacchetti dopo un lavaggio"
            triggers = [
                "Vedere subito come cade davvero addosso a una persona normale allo specchio (non modella da studio)",
                "Conoscere pesantezza reale del cotone (GSM) e quale taglia prendere senza sbagliare",
                "Prezzo onesto su TikTok Shop rispetto a brand identici venduti al triplo",
            ]
        else:
            persona = "Acquirenti TikTok Shop Italia 22-48 anni che comprano d'impulso solo se vedono l'oggetto in una casa vera"
            triggers = [
                "Dimostrazione visiva immediata nei primi 2 secondi in casa reale con iPhone",
                "Risoluzione dei dubbi più frequenti letti nei commenti",
            ]

        return schemas.ProductTruthSheet(
            product_id=product["id"],
            campaign_mode=schemas.CampaignMode.TIKTOK_SHOP,
            canonical_name=product["product_name"],
            visual_invariants=[
                "Colore esatto, taglio, cuciture, cappuccio/colletto e proporzioni identici 1:1 alla foto originale del prodotto",
                "Luce naturale domestica o spogliatoio palestra scattata con iPhone (leggera grana sensore reale, zero luci da studio)",
                "Mani anatomiche naturali a 5 dita e postura spontanea non in posa",
            ],
            forbidden_hallucinations=[
                "MAI aggiungere loghi, scritte, zip o tasche assenti nella foto reale del prodotto (Product Mismatch Ban)",
                "MAI generare pelle di plastica liscia da IA o sfondi finti iper-sfocati",
                "MAI inserire contatori '1/6 ->' o targhette promozionali finte",
            ],
            target_persona=persona,
            emotional_triggers=triggers,
            reference_image_paths=prod_imgs,
            real_video_clip_paths=[],
        )


truth_sheet_builder = TruthSheetBuilder()
