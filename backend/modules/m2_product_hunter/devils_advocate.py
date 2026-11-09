"""Devil's Advocate Cynical Evaluation Engine.

Brutally honest mathematical unit economics and AI feasibility assessment.
Calculates net profit, orders needed to hit target income (50€-200€/month),
and estimated Italian impressions required under conservative conversion rates.
"""

import math
from typing import Dict, List, Optional
from backend.config import settings
from backend.core.schemas import (
    DevilsAdvocateVerdict,
    FeasibilityCategory,
    ProductStatus,
)
from backend.modules.m2_product_hunter.feasibility_matrix import feasibility_matrix


class DevilsAdvocateEngine:
    """Cynical decision gatekeeper. Protects creator time and prevents shadowbans."""

    def __init__(self, monthly_goal_eur: Optional[float] = None):
        self.monthly_goal = monthly_goal_eur or settings.MONTHLY_INCOME_GOAL_EUR

    def evaluate_product(
        self,
        product_name: str,
        price_eur: float,
        commission_pct: float,
        category: str = "",
        description: str = ""
    ) -> DevilsAdvocateVerdict:
        """Run ruthless mathematical and morphological audit."""
        # 1. Calcolo Unit Economics
        if price_eur <= 0 or commission_pct <= 0:
            return DevilsAdvocateVerdict(
                net_profit_per_sale=0.0,
                target_sales_for_goal=999999,
                est_views_needed=99999999,
                ai_feasibility_score=1.0,
                feasibility_category=FeasibilityCategory.FORBIDDEN_CATEGORY,
                status=ProductStatus.REJECTED,
                verdict_explanation="Dati di prezzo o commissione non validi (<= 0)."
            )

        net_profit = round(price_eur * (commission_pct / 100.0), 2)
        if net_profit > 0:
            target_sales = math.ceil(self.monthly_goal / net_profit)
        else:
            target_sales = 999999

        # Stima Views in Italia con tasso di conversione prudente (0.05% - 0.20%)
        # Default est_views_needed calcolato sulla media (0.10% = 0.001)
        est_views_needed = int(target_sales / 0.001)

        # 2. Analisi Fattibilità Morfologica IA
        ai_score, feas_cat, reasons = feasibility_matrix.evaluate(
            product_name=product_name,
            category=category,
            description=description
        )

        reasons_text = " ".join(reasons)

        # 3. Decisione Cinica dell'Avvocato del Diavolo
        # Criterio A: Categoria vietata o ban policy
        if feas_cat == FeasibilityCategory.FORBIDDEN_CATEGORY:
            explanation = (
                f"SCARTATO: Prodotto appartenente a categoria ad alto rischio policy. "
                f"{reasons_text}"
            )
            return DevilsAdvocateVerdict(
                net_profit_per_sale=net_profit,
                target_sales_for_goal=target_sales,
                est_views_needed=est_views_needed,
                ai_feasibility_score=ai_score,
                feasibility_category=feas_cat,
                status=ProductStatus.REJECTED,
                verdict_explanation=explanation
            )

        # Criterio B: Margine netto troppo basso (< 1.50€ a vendita)
        if net_profit < 1.50:
            explanation = (
                f"SCARTATO: Margine da fame ({net_profit:.2f}€ a vendita). "
                f"Per raggiungere {self.monthly_goal:.0f}€/mese servirebbero {target_sales} vendite "
                f"e circa {est_views_needed:,} visualizzazioni in Italia. "
                f"Troppo lavoro e rischio resi per una commissione irrisoria."
            )
            return DevilsAdvocateVerdict(
                net_profit_per_sale=net_profit,
                target_sales_for_goal=target_sales,
                est_views_needed=est_views_needed,
                ai_feasibility_score=ai_score,
                feasibility_category=feas_cat,
                status=ProductStatus.REJECTED,
                verdict_explanation=explanation
            )

        # Criterio C: Fattibilità IA insufficiente (< 6.0)
        if ai_score < settings.MIN_AI_FEASIBILITY_SCORE:
            explanation = (
                f"SCARTATO: Punteggio di fattibilità IA insufficiente ({ai_score}/10). "
                f"{reasons_text} Rischio elevato di deformazione e penalità 'Product Mismatch'."
            )
            return DevilsAdvocateVerdict(
                net_profit_per_sale=net_profit,
                target_sales_for_goal=target_sales,
                est_views_needed=est_views_needed,
                ai_feasibility_score=ai_score,
                feasibility_category=feas_cat,
                status=ProductStatus.REJECTED,
                verdict_explanation=explanation
            )

        # Criterio D: Volume di views irrealistico (> 200.000 views per 100€)
        if est_views_needed > 200000:
            explanation = (
                f"SCARTATO: Richiesta views esagerata ({est_views_needed:,} views) per ottenere "
                f"{self.monthly_goal:.0f}€/mese. Il rapporto sforzo/rendimento è sfavorevole."
            )
            return DevilsAdvocateVerdict(
                net_profit_per_sale=net_profit,
                target_sales_for_goal=target_sales,
                est_views_needed=est_views_needed,
                ai_feasibility_score=ai_score,
                feasibility_category=feas_cat,
                status=ProductStatus.REJECTED,
                verdict_explanation=explanation
            )

        # Se supera tutti i filtri: APPROVATO
        explanation = (
            f"APPROVATO: Ottima combinazione economica e visiva. "
            f"Margine netto di {net_profit:.2f}€ per singola vendita ({commission_pct:.1f}% su {price_eur:.2f}€). "
            f"Per l'obiettivo di {self.monthly_goal:.0f}€ servono appena {target_sales} vendite mensili "
            f"e circa {est_views_needed:,} visualizzazioni stimate (CR 0.10%). "
            f"Fattibilità IA: {ai_score}/10 ({reasons_text}). Ideale per carosello/video UGC nativo."
        )

        return DevilsAdvocateVerdict(
            net_profit_per_sale=net_profit,
            target_sales_for_goal=target_sales,
            est_views_needed=est_views_needed,
            ai_feasibility_score=ai_score,
            feasibility_category=feas_cat,
            status=ProductStatus.APPROVED,
            verdict_explanation=explanation
        )


devils_advocate = DevilsAdvocateEngine()

