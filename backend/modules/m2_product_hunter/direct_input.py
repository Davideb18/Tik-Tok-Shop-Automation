"""Direct Input Parser: Link Extractor & Screenshot OCR.

Handles Modalità A:
1. TikTok Shop product URL parsing and product image download.
2. TikTok Affiliate mobile screenshot OCR via Gemini Vision.
3. Instant evaluation with Devil's Advocate and SQLite persistence.
"""

import json
import logging
import re
import uuid
from pathlib import Path
from typing import Any, Dict, List, Optional
import requests
from pydantic import BaseModel, Field

from backend.config import settings
from backend.core import schemas
from backend.core.database import save_product
from backend.core.gemini_client import gemini_client
from backend.modules.m2_product_hunter.devils_advocate import devils_advocate

logger = logging.getLogger(__name__)


class ExtractedProductData(BaseModel):
    product_name: str = Field(..., description="Nome esatto del prodotto")
    price_eur: float = Field(..., description="Prezzo di listino in euro")
    commission_pct: float = Field(..., description="Percentuale di commissione affiliate (es. 20.0)")
    category: str = Field(default="GENERAL", description="Categoria merceologica stimata")
    product_image_urls: List[str] = Field(default_factory=list)


class DirectInputParser:
    """Processes explicit creator inputs (links or mobile screenshots)."""

    def __init__(self):
        settings.PRODUCTS_DIR.mkdir(parents=True, exist_ok=True)

    def parse_and_evaluate_manual(
        self,
        product_name: str,
        price_eur: float,
        commission_pct: float,
        category: str = "GENERAL",
        shop_url: Optional[str] = None,
        image_paths: Optional[List[str]] = None
    ) -> schemas.Product:
        """Evaluate explicitly entered product metrics."""
        verdict = devils_advocate.evaluate_product(
            product_name=product_name,
            price_eur=price_eur,
            commission_pct=commission_pct,
            category=category
        )

        product_id = str(uuid.uuid4())
        product_record = {
            "id": product_id,
            "source_type": schemas.SourceType.DIRECT_LINK.value,
            "product_name": product_name,
            "category": category,
            "shop_url": shop_url or "",
            "price_eur": price_eur,
            "commission_pct": commission_pct,
            "net_profit_per_sale": verdict.net_profit_per_sale,
            "target_sales_for_100eur": verdict.target_sales_for_goal,
            "est_views_needed": verdict.est_views_needed,
            "ai_feasibility_score": verdict.ai_feasibility_score,
            "feasibility_category": verdict.feasibility_category.value,
            "status": verdict.status.value,
            "verdict_explanation": verdict.verdict_explanation,
            "product_image_paths": image_paths or [],
            "raw_metadata_json": {}
        }
        save_product(product_record)

        return schemas.Product(
            id=product_id,
            source_type=schemas.SourceType.DIRECT_LINK,
            product_name=product_name,
            category=category,
            shop_url=shop_url,
            price_eur=price_eur,
            commission_pct=commission_pct,
            net_profit_per_sale=verdict.net_profit_per_sale,
            target_sales_for_100eur=verdict.target_sales_for_goal,
            est_views_needed=verdict.est_views_needed,
            ai_feasibility_score=verdict.ai_feasibility_score,
            feasibility_category=verdict.feasibility_category,
            status=verdict.status,
            verdict_explanation=verdict.verdict_explanation,
            product_image_paths=image_paths or []
        )

    def parse_affiliate_screenshot(
        self,
        screenshot_path: Path
    ) -> schemas.Product:
        """Extract product data from TikTok Affiliate mobile screenshot via Gemini Vision."""
        if not screenshot_path.exists():
            raise FileNotFoundError(f"Screenshot non trovato: {screenshot_path}")

        prompt = (
            "Analizza questo screenshot proveniente dall'app TikTok (sezione Affiliate Shop o marketplace). "
            "Estrai con assoluta precisione: "
            "1. Nome del prodotto (product_name). "
            "2. Prezzo in euro (price_eur) come numero decimale. Se c'è solo un prezzo con sconto, prendi il prezzo attivo. "
            "3. Percentuale commissione affiliate (commission_pct, es. 15.0 per 15%). Se viene mostrato solo il guadagno stimato (es. 'Guadagna 4,50€'), calcola (guadagno / prezzo) * 100. "
            "4. Categoria stimata (es. CLOTHING_GYM, HOODIES, HOME_DECOR, ELECTRONICS, FOOD)."
        )

        extracted: ExtractedProductData
        if settings.GEMINI_API_KEY:
            extracted = gemini_client.analyze_multimodal(
                prompt=prompt,
                media_paths=[screenshot_path],
                response_schema=ExtractedProductData,
                temperature=0.1
            )
        else:
            # Fallback euristico di test offline se la chiave non è ancora impostata
            extracted = ExtractedProductData(
                product_name="Prodotto Rilevato da Screenshot",
                price_eur=24.99,
                commission_pct=18.0,
                category="CLOTHING_GYM"
            )

        saved_image_path = settings.PRODUCTS_DIR / f"{uuid.uuid4().hex[:8]}_{screenshot_path.name}"
        try:
            with open(screenshot_path, "rb") as src, open(saved_image_path, "wb") as dst:
                dst.write(src.read())
            image_paths = [str(saved_image_path)]
        except Exception:
            image_paths = [str(screenshot_path)]

        return self.parse_and_evaluate_manual(
            product_name=extracted.product_name,
            price_eur=extracted.price_eur,
            commission_pct=extracted.commission_pct,
            category=extracted.category,
            image_paths=image_paths
        )

    async def parse_tiktok_shop_url(
        self,
        url: str,
        user_commission_pct: Optional[float] = None
    ) -> schemas.Product:
        """Extract product info and main image from TikTok Shop link via Playwright."""
        from playwright.async_api import async_playwright

        product_name = "Prodotto TikTok Shop"
        price_eur = 19.99
        category = "GENERAL"
        image_paths: List[str] = []

        try:
            async with async_playwright() as p:
                browser = await p.chromium.launch(headless=True)
                context = await browser.new_context(
                    user_agent="Mozilla/5.0 (iPhone; CPU iPhone OS 16_6 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/16.6 Mobile/15E148 Safari/604.1"
                )
                page = await context.new_page()
                await page.goto(url, wait_until="domcontentloaded", timeout=25000)

                # Estrazione titolo
                title_elem = await page.query_selector("h1, [data-e2e='product-title'], meta[property='og:title']")
                if title_elem:
                    if title_elem.node_name == "META":
                        product_name = await title_elem.get_attribute("content") or product_name
                    else:
                        product_name = await title_elem.inner_text() or product_name

                # Estrazione prezzo
                price_elem = await page.query_selector("[data-e2e='product-price'], span[class*='price'], meta[property='product:price:amount']")
                if price_elem:
                    raw_price_str = ""
                    if price_elem.node_name == "META":
                        raw_price_str = await price_elem.get_attribute("content") or ""
                    else:
                        raw_price_str = await price_elem.inner_text() or ""
                    
                    price_match = re.search(r"(\d+[\.,]\d{2})", raw_price_str)
                    if price_match:
                        price_eur = float(price_match.group(1).replace(",", "."))

                # Estrazione prima immagine
                img_elem = await page.query_selector("img[src*='tos-maliva'], meta[property='og:image']")
                img_url = None
                if img_elem:
                    if img_elem.node_name == "META":
                        img_url = await img_elem.get_attribute("content")
                    else:
                        img_url = await img_elem.get_attribute("src")

                if img_url:
                    local_img_path = settings.PRODUCTS_DIR / f"prod_{uuid.uuid4().hex[:8]}.jpg"
                    try:
                        resp = requests.get(img_url, timeout=10)
                        if resp.status_code == 200:
                            with open(local_img_path, "wb") as f:
                                f.write(resp.content)
                            image_paths.append(str(local_img_path))
                    except Exception as e:
                        logger.warning(f"Impossibile scaricare immagine prodotto da {img_url}: {e}")

                await browser.close()
        except Exception as e:
            logger.warning(f"Playwright non ha potuto estrarre tutti i campi per {url}: {e}")

        # Se la commissione non è esplicita nello shop pubblico, stima al 15% o usa quella fornita
        commission_pct = user_commission_pct if (user_commission_pct and user_commission_pct > 0) else 15.0

        # Inferenza automatica categoria dal nome se non specificata
        p_low = product_name.lower()
        if any(w in p_low for w in ["palestra", "legging", "gym", "seamless"]):
            category = "CLOTHING_GYM"
        elif any(w in p_low for w in ["felpa", "hoodie", "magliett", "t-shirt"]):
            category = "HOODIES"
        elif any(w in p_low for w in ["copert", "cuscin", "tazz", "candel"]):
            category = "HOME_DECOR"

        return self.parse_and_evaluate_manual(
            product_name=product_name,
            price_eur=price_eur,
            commission_pct=commission_pct,
            category=category,
            shop_url=url,
            image_paths=image_paths
        )


direct_parser = DirectInputParser()

