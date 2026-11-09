"""AI Feasibility Matrix & Morphology Risk Engine.

Evaluates whether a physical product can be reliably generated, worn,
or staged in authentic Italian UGC scenes (iPhone mirror selfie, natural light)
without AI hallucinations, shape deformities, or TikTok Shop Product Mismatch bans.
"""

import re
from typing import Dict, List, Tuple
from backend.core.schemas import FeasibilityCategory

# ---------------------------------------------------------------------------
# Category Keyword Roots (Stem-friendly for plural and singular matching)
# ---------------------------------------------------------------------------

FORBIDDEN_KEYWORD_ROOTS = [
    "integrator", "dimagran", "pillol", "crema curativ", "candit",
    "gommos", "caramell", "cibo", "snack", "sbiancant", "medic",
    "farmac", "protesi", "terapi", "antirughe", "cicatric", "olio cbd",
    "detox", "brucia grassi", "supplement", "weight loss", "cure"
]

COMPLEX_MECHANICAL_ROOTS = [
    "drone", "smartwatch", "scheda madre", "display oled", "microscop",
    "circuit", "motor", "laser", "bluetooth anc", "telecamera",
    "precisione", "smartphone", "scheda grafic", "meccanism", "orologio digital"
]

WEARABLE_ROOTS = [
    "felp", "hoodie", "t-shirt", "magliett", "completo palestra", "tut",
    "legging", "pantalon", "calz", "top", "canott", "giacc", "cappell",
    "berrett", "sciarpa", "guant", "cintur", "activewear", "gymwear",
    "oversized", "streetwear", "corsett"
]

HOME_AESTHETIC_ROOTS = [
    "copert", "cuscin", "tazz", "borraccia", "candel", "lampada",
    "scatola regal", "calendario avvento", "portachiav", "diffusore arom",
    "organizer", "tappet", "peluche", "borsa tela", "shopper"
]


class FeasibilityMatrixEngine:
    """Deterministic morphological risk evaluator for TikTok Shop affiliate products."""

    @classmethod
    def evaluate(
        cls,
        product_name: str,
        category: str = "",
        description: str = ""
    ) -> Tuple[float, FeasibilityCategory, List[str]]:
        """Calculate AI Feasibility Score (1.0 to 10.0), Category, and Risk Breakdown.

        Returns:
            Tuple of (score, FeasibilityCategory, list_of_reasons)
        """
        text_corpus = f"{product_name} {category} {description}".lower()
        risks: List[str] = []

        # 1. Check Forbidden / High-Ban Categories
        for kw in FORBIDDEN_KEYWORD_ROOTS:
            if re.search(r"\b" + re.escape(kw) + r"\w*", text_corpus):
                risks.append(
                    f"Categoria ad alto rischio ban TikTok Shop rilevata: radice '{kw}'. "
                    "Claim medici, alimentari o cosmetici curativi causano sospensione del carrello arancione."
                )
                return 1.5, FeasibilityCategory.FORBIDDEN_CATEGORY, risks

        # 2. Check Complex Mechanical / Electronics
        for kw in COMPLEX_MECHANICAL_ROOTS:
            if re.search(r"\b" + re.escape(kw) + r"\w*", text_corpus):
                risks.append(
                    f"Rilevato prodotto ad alta complessità visiva/meccanica: radice '{kw}'. "
                    "L'IA rischia allucinazioni su porte, dettagli fisici e finiture, "
                    "innescando la policy 'Product Mismatch' di TikTok Shop."
                )
                return 4.0, FeasibilityCategory.COMPLEX_MECHANICAL, risks

        # 3. Check Wearable Simple (Highest Feasibility & Conversion)
        is_wearable = False
        for kw in WEARABLE_ROOTS:
            if re.search(r"\b" + re.escape(kw) + r"\w*", text_corpus):
                is_wearable = True
                break

        if is_wearable:
            base_score = 9.4
            if any(term in text_corpus for term in ["ricamo complesso", "stampa dorata", "olografic"]):
                base_score = 8.5
                risks.append("Pattern o finiture complesse: richiede verifica attenta sul compositing del logo.")
            else:
                risks.append("Abbigliamento ad alta resa: perfetto per selfie allo specchio UGC e caroselli prima/dopo.")
            return base_score, FeasibilityCategory.WEARABLE_SIMPLE, risks

        # 4. Check Home Aesthetic & Decor
        is_home_aesthetic = False
        for kw in HOME_AESTHETIC_ROOTS:
            if re.search(r"\b" + re.escape(kw) + r"\w*", text_corpus):
                is_home_aesthetic = True
                break

        if is_home_aesthetic:
            risks.append("Oggetto estetico stabile: ottima resa in contesti casalinghi e packaging regalo.")
            return 8.8, FeasibilityCategory.HOME_AESTHETIC, risks

        # 5. Default generic simple product
        risks.append("Prodotto generico: fattibilità media, richiede verifica manuale del prodotto reale.")
        return 6.5, FeasibilityCategory.ACCESSORIES_SIMPLE, risks


feasibility_matrix = FeasibilityMatrixEngine()
