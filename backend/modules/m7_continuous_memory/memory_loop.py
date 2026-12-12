"""Continuous Memory & Self-Improving Post-Mortem Engine (Modulo 7).

Closes the feedback loop across both TikTok Shop & App Promo campaigns:
1. Collects 24H / 72H / 7D metrics automatically from public TikTok post URLs
   or manual/screenshot Studio snapshots.
2. Compares real engagement/sales against the campaign's hook & format blueprint.
3. Updates rule confidence weights in SQLite (`learned_rules`) and indexes
   causal lessons into ChromaDB (`internal_evolution`) so future campaigns evolve automatically.
"""

import hashlib
import logging
from typing import Any, Dict, Optional

from backend.config import settings
from backend.core import schemas
from backend.core.database import (
    get_campaign,
    get_db_connection,
    get_product,
    get_top_learned_rules,
    list_campaigns,
    log_performance,
    upsert_learned_rule,
)
from backend.core.gemini_client import gemini_client
from backend.core.vector_store import vector_store
from backend.modules.m3_reverse_engineer.dual_downloader import dual_downloader

logger = logging.getLogger(__name__)


class EvolutionaryMemoryEngine:
    """Evaluates published campaign outcomes and updates evolutionary prompt weights."""

    def get_archetype_leaderboard(self, product_id: Optional[str] = None) -> list:
        """Aggregate real TikTok views, saves rate, and conversions per CreativeArchetype."""
        campaigns = list_campaigns(product_id=product_id, limit=200)
        if not campaigns:
            return []

        stats: Dict[str, Dict[str, Any]] = {}
        with get_db_connection() as conn:
            for camp in campaigns:
                bp = camp.get("slide_or_scene_blueprint_json") or {}
                arch = bp.get("creative_archetype") or "POV_RELATABLE_PROBLEM_TO_DEMO"
                row = conn.execute(
                    """
                    SELECT MAX(views_count) as max_views,
                           MAX(likes_count) as max_likes,
                           MAX(saves_count) as max_saves,
                           MAX(orders_count) as max_orders,
                           MAX(commission_earned_eur) as max_eur
                    FROM performance_logs WHERE campaign_id = ?
                    """,
                    (camp["id"],),
                ).fetchone()

                if arch not in stats:
                    stats[arch] = {
                        "archetype": arch,
                        "campaigns_count": 0,
                        "measured_count": 0,
                        "total_views": 0,
                        "total_saves": 0,
                        "total_conversions": 0,
                        "total_eur": 0.0,
                    }
                stats[arch]["campaigns_count"] += 1
                if row and row["max_views"] is not None:
                    stats[arch]["measured_count"] += 1
                    stats[arch]["total_views"] += int(row["max_views"] or 0)
                    stats[arch]["total_saves"] += int(row["max_saves"] or 0)
                    stats[arch]["total_conversions"] += int(row["max_orders"] or 0)
                    stats[arch]["total_eur"] += float(row["max_eur"] or 0.0)

        leaderboard = []
        for s in stats.values():
            m_cnt = max(s["measured_count"], 1)
            avg_views = round(s["total_views"] / m_cnt, 1) if s["measured_count"] > 0 else 0.0
            save_rate = round((s["total_saves"] / s["total_views"]) * 100.0, 2) if s["total_views"] > 0 else 0.0
            # Composite ROI score blending views, saves %, and real conversions/downloads
            roi_score = round(
                (avg_views / 1000.0) * 1.5
                + save_rate * 2.0
                + s["total_conversions"] * 4.0
                + s["total_eur"] * 0.5,
                2,
            )
            leaderboard.append({
                **s,
                "avg_views": avg_views,
                "save_rate_pct": save_rate,
                "roi_score": roi_score,
            })

        leaderboard.sort(key=lambda x: (x["roi_score"], x["avg_views"]), reverse=True)
        return leaderboard

    def get_dashboard_analytics(self) -> Dict[str, Any]:
        """Return compact executive KPIs for the React Dashboard."""
        all_camps = list_campaigns(limit=200)
        leaderboard = self.get_archetype_leaderboard()
        top_rules = get_top_learned_rules(limit=15)

        total_views = sum(x["total_views"] for x in leaderboard)
        total_saves = sum(x["total_saves"] for x in leaderboard)
        total_conversions = sum(x["total_conversions"] for x in leaderboard)
        total_eur = round(sum(x["total_eur"] for x in leaderboard), 2)

        return {
            "total_campaigns": len(all_camps),
            "rendered_campaigns": sum(1 for c in all_camps if c.get("status") == "RENDERED"),
            "total_views": total_views,
            "total_saves": total_saves,
            "total_conversions": total_conversions,
            "total_commission_eur": total_eur,
            "archetype_leaderboard": leaderboard,
            "top_learned_rules": top_rules,
        }

    async def collect_public_url_metrics_and_evolve(
        self,
        campaign_id: str,
        public_tiktok_url: str,
        checkpoint: schemas.CheckpointInterval = schemas.CheckpointInterval.CHECK_24H
    ) -> schemas.PostMortemReport:
        """Scrape public TikTok URL metrics automatically and trigger post-mortem learning."""
        downloaded = await dual_downloader.download_post(public_tiktok_url, product_id=campaign_id)
        snapshot = schemas.PerformanceSnapshot(
            campaign_id=campaign_id,
            checkpoint=checkpoint,
            views_count=downloaded.views_count,
            likes_count=downloaded.likes_count,
            comments_count=downloaded.comments_count,
            shares_count=downloaded.shares_count,
            saves_count=downloaded.saves_count,
            capture_source="PUBLIC_SCRAPER",
        )
        return self.record_snapshot_and_evolve(snapshot)

    def record_snapshot_and_evolve(
        self,
        snapshot: schemas.PerformanceSnapshot
    ) -> schemas.PostMortemReport:
        """Persist performance checkpoint, diagnose win/flop causes, and update rule weights."""
        log_performance(snapshot.model_dump())

        camp = get_campaign(snapshot.campaign_id)
        if not camp:
            raise ValueError(f"Campagna '{snapshot.campaign_id}' non trovata.")
        product = get_product(camp["product_id"]) or {"category": "GENERAL", "product_name": "Prodotto"}
        bp = camp.get("slide_or_scene_blueprint_json") or {}

        views = snapshot.views_count
        saves_ratio = (snapshot.saves_count / views) if views > 0 else 0.0

        # Classify performance tier deterministically
        if views >= 15000 or snapshot.orders_count >= 4 or saves_ratio >= 0.035:
            tier = "VIRAL"
            delta = 0.6
        elif views >= 3500 or snapshot.orders_count >= 1 or saves_ratio >= 0.018:
            tier = "PROFITABLE"
            delta = 0.35
        elif views >= 800:
            tier = "AVERAGE"
            delta = 0.05
        else:
            tier = "FLOP"
            delta = -0.5

        report: Optional[schemas.PostMortemReport] = None
        if settings.GEMINI_API_KEY:
            try:
                prompt = (
                    "Analizza questi risultati reali di una campagna TikTok Italia e genera un PostMortemReport.\n"
                    f"PRODOTTO/APP: {product.get('product_name')} ({product.get('category')})\n"
                    f"FORMATO: {camp.get('selected_format')} | HOOK: {camp.get('title_hook')}\n"
                    f"METRICHE ({snapshot.checkpoint.value}): Views={views}, Likes={snapshot.likes_count}, "
                    f"Saves={snapshot.saves_count}, Orders/Conversions={snapshot.orders_count}, "
                    f"Commissioni={snapshot.commission_earned_eur}€.\n"
                    "Estrai una regola pratica sintetica da replicare (se successo) o evitare (se flop)."
                )
                report = gemini_client.generate_structured(
                    prompt=prompt,
                    response_schema=schemas.PostMortemReport,
                    model=settings.MODEL_REASONING_PRO,
                    temperature=0.2,
                )
                report.campaign_id = snapshot.campaign_id
                report.views = views
                report.confidence_delta = delta
            except Exception as e:
                logger.warning(f"Post-mortem fallback deterministico ({e})")

        if report is None:
            hook_used = camp.get("title_hook", "Hook iniziale")
            fmt_used = camp.get("selected_format", "PHOTO_CAROUSEL")
            if delta > 0:
                rule_txt = (
                    f"REPLICA [{product.get('category')}]: Formato {fmt_used} con apertura "
                    f"'{hook_used[:65]}' genera alto tasso di salvataggi ({saves_ratio*100:.1f}%) e conversioni."
                )
                succ_f = f"Forte retention sull'hook e chiarezza visiva nelle {len(bp.get('slides', []))} slide/scene."
                fail_f = None
            else:
                rule_txt = (
                    f"EVITA [{product.get('category')}]: Apertura '{hook_used[:65]}' troppo debole ({views} views); "
                    "passare a hook basato su errore comune o curiosity loop più netto nei primi 2 secondi."
                )
                succ_f = None
                fail_f = "Basso tasso di stop-scroll nella prima slide / primi 2 secondi."

            report = schemas.PostMortemReport(
                campaign_id=snapshot.campaign_id,
                performance_tier=tier,
                views=views,
                primary_success_factor=succ_f,
                primary_failure_factor=fail_f,
                extracted_rule=rule_txt,
                rule_category=schemas.RuleCategory.HOOK,
                confidence_delta=delta,
            )

        # Update SQLite learned_rules + ChromaDB internal_evolution
        rule_id = "evo-" + hashlib.sha256(f"{product.get('category')}:{report.extracted_rule[:50]}".encode()).hexdigest()[:12]
        base_weight = max(0.2, round(1.5 + delta, 2))
        upsert_learned_rule({
            "id": rule_id,
            "rule_category": report.rule_category.value,
            "rule_statement": report.extracted_rule,
            "target_niche": product.get("category", "GENERAL"),
            "format_applicability": camp.get("selected_format", "BOTH"),
            "confidence_weight": base_weight,
            "success_count": 1 if delta > 0 else 0,
            "failure_count": 1 if delta < 0 else 0,
        })

        vector_store.add_evolution_insight(
            insight_id=f"pm-{snapshot.campaign_id[:8]}-{snapshot.checkpoint.value}",
            insight_text=report.extracted_rule,
            metadata={
                "campaign_id": snapshot.campaign_id,
                "niche": product.get("category", "GENERAL"),
                "format": camp.get("selected_format", "PHOTO_CAROUSEL"),
                "performance_tier": report.performance_tier,
                "views": views,
                "confidence_weight": base_weight,
            },
        )
        return report


evolutionary_memory = EvolutionaryMemoryEngine()
