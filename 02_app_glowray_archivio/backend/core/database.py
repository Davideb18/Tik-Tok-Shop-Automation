"""SQLite Database Layer for TikTok Shop Automation.

Thread-safe SQLite manager with Write-Ahead Logging (WAL) and foreign keys enabled.
Supports relational persistence for products, competitor analyses, campaigns,
performance snapshots, and continuously learned rules.
"""

import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, Generator, List, Optional
import uuid

from backend.config import settings


def dict_factory(cursor: sqlite3.Cursor, row: tuple) -> Dict[str, Any]:
    """Convert SQLite row tuple into a python dictionary."""
    fields = [column[0] for column in cursor.description]
    return dict(zip(fields, row))


@contextmanager
def get_db_connection() -> Generator[sqlite3.Connection, None, None]:
    """Yield a configured SQLite connection with WAL mode and foreign keys enabled."""
    settings.DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(settings.DB_PATH, timeout=30.0)
    conn.row_factory = dict_factory
    conn.execute("PRAGMA journal_mode=WAL;")
    conn.execute("PRAGMA foreign_keys=ON;")
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_db() -> None:
    """Initialize all SQLite tables and operational indexes."""
    with get_db_connection() as conn:
        conn.executescript("""
        -- 1. Prodotti e Schede di Valutazione (M2)
        CREATE TABLE IF NOT EXISTS products (
            id TEXT PRIMARY KEY,
            source_type TEXT NOT NULL,
            product_name TEXT NOT NULL,
            category TEXT NOT NULL,
            shop_url TEXT,
            price_eur REAL NOT NULL,
            commission_pct REAL NOT NULL,
            net_profit_per_sale REAL NOT NULL,
            target_sales_for_100eur INTEGER NOT NULL,
            est_views_needed INTEGER NOT NULL,
            ai_feasibility_score REAL NOT NULL,
            feasibility_category TEXT NOT NULL,
            status TEXT NOT NULL,
            verdict_explanation TEXT NOT NULL,
            product_image_paths TEXT,
            raw_metadata_json TEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        );
        CREATE INDEX IF NOT EXISTS idx_products_status ON products(status);
        CREATE INDEX IF NOT EXISTS idx_products_created ON products(created_at DESC);

        -- 2. Reverse Engineering Competitor (M3)
        CREATE TABLE IF NOT EXISTS competitor_analyses (
            id TEXT PRIMARY KEY,
            product_id TEXT NOT NULL,
            source_url TEXT NOT NULL,
            media_type TEXT NOT NULL,
            slide_or_scene_count INTEGER NOT NULL,
            hook_type TEXT NOT NULL,
            hook_text TEXT,
            visual_setting TEXT,
            estimated_creator_demographic TEXT,
            conversion_triggers TEXT,
            full_gemini_analysis_json TEXT NOT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (product_id) REFERENCES products(id) ON DELETE CASCADE
        );
        CREATE INDEX IF NOT EXISTS idx_comp_product_id ON competitor_analyses(product_id);

        -- 3. Campagne & Blueprint di Generazione (M4)
        CREATE TABLE IF NOT EXISTS campaigns (
            id TEXT PRIMARY KEY,
            product_id TEXT NOT NULL,
            recommended_format TEXT NOT NULL,
            selected_format TEXT NOT NULL,
            title_hook TEXT NOT NULL,
            slide_or_scene_blueprint_json TEXT NOT NULL,
            generation_prompts_json TEXT,
            qa_iterations_count INTEGER DEFAULT 1,
            qa_final_score REAL,
            status TEXT NOT NULL,
            telegram_message_id TEXT,
            public_tiktok_url TEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (product_id) REFERENCES products(id) ON DELETE CASCADE
        );
        CREATE INDEX IF NOT EXISTS idx_campaigns_status ON campaigns(status);

        -- 4. Asset Fisici Generati (M4, M5)
        CREATE TABLE IF NOT EXISTS campaign_assets (
            id TEXT PRIMARY KEY,
            campaign_id TEXT NOT NULL,
            asset_type TEXT NOT NULL,
            file_path TEXT NOT NULL,
            sequence_order INTEGER DEFAULT 0,
            qa_score REAL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (campaign_id) REFERENCES campaigns(id) ON DELETE CASCADE
        );
        CREATE INDEX IF NOT EXISTS idx_assets_campaign ON campaign_assets(campaign_id);

        -- 5. Monitoraggio Performance nel Tempo (M7)
        CREATE TABLE IF NOT EXISTS performance_logs (
            id TEXT PRIMARY KEY,
            campaign_id TEXT NOT NULL,
            checkpoint TEXT NOT NULL,
            views_count INTEGER NOT NULL DEFAULT 0,
            likes_count INTEGER NOT NULL DEFAULT 0,
            comments_count INTEGER NOT NULL DEFAULT 0,
            shares_count INTEGER NOT NULL DEFAULT 0,
            saves_count INTEGER NOT NULL DEFAULT 0,
            orders_count INTEGER DEFAULT 0,
            commission_earned_eur REAL DEFAULT 0.0,
            capture_source TEXT NOT NULL,
            logged_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (campaign_id) REFERENCES campaigns(id) ON DELETE CASCADE
        );
        CREATE INDEX IF NOT EXISTS idx_perf_campaign ON performance_logs(campaign_id);

        -- 6. Memoria Continua Regole Apprese (M7)
        CREATE TABLE IF NOT EXISTS learned_rules (
            id TEXT PRIMARY KEY,
            rule_category TEXT NOT NULL,
            rule_statement TEXT NOT NULL,
            target_niche TEXT NOT NULL,
            format_applicability TEXT NOT NULL,
            confidence_weight REAL DEFAULT 1.0,
            success_count INTEGER DEFAULT 0,
            failure_count INTEGER DEFAULT 0,
            last_updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        );
        CREATE INDEX IF NOT EXISTS idx_rules_niche ON learned_rules(target_niche);
        CREATE INDEX IF NOT EXISTS idx_rules_weight ON learned_rules(confidence_weight DESC);
        """)


# ---------------------------------------------------------------------------
# CRUD Helpers
# ---------------------------------------------------------------------------

def save_product(product_data: Dict[str, Any]) -> str:
    """Insert or replace a product evaluation record."""
    product_id = product_data.get("id") or str(uuid.uuid4())
    image_paths_json = json.dumps(product_data.get("product_image_paths", []))
    raw_meta_json = json.dumps(product_data.get("raw_metadata_json") or {})

    with get_db_connection() as conn:
        conn.execute("""
            INSERT OR REPLACE INTO products (
                id, source_type, product_name, category, shop_url,
                price_eur, commission_pct, net_profit_per_sale,
                target_sales_for_100eur, est_views_needed, ai_feasibility_score,
                feasibility_category, status, verdict_explanation,
                product_image_paths, raw_metadata_json
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            product_id,
            product_data["source_type"],
            product_data["product_name"],
            product_data["category"],
            product_data.get("shop_url"),
            float(product_data["price_eur"]),
            float(product_data["commission_pct"]),
            float(product_data["net_profit_per_sale"]),
            int(product_data["target_sales_for_100eur"]),
            int(product_data["est_views_needed"]),
            float(product_data["ai_feasibility_score"]),
            product_data["feasibility_category"],
            product_data["status"],
            product_data["verdict_explanation"],
            image_paths_json,
            raw_meta_json
        ))
    return product_id


def get_product(product_id: str) -> Optional[Dict[str, Any]]:
    """Retrieve product by ID."""
    with get_db_connection() as conn:
        cursor = conn.execute("SELECT * FROM products WHERE id = ?", (product_id,))
        row = cursor.fetchone()
        if not row:
            return None
        row["product_image_paths"] = json.loads(row["product_image_paths"] or "[]")
        row["raw_metadata_json"] = json.loads(row["raw_metadata_json"] or "{}")
        return row


def list_products(status: Optional[str] = None, limit: int = 50) -> List[Dict[str, Any]]:
    """List products with optional status filter."""
    with get_db_connection() as conn:
        if status:
            cursor = conn.execute(
                "SELECT * FROM products WHERE status = ? ORDER BY created_at DESC LIMIT ?",
                (status, limit)
            )
        else:
            cursor = conn.execute(
                "SELECT * FROM products ORDER BY created_at DESC LIMIT ?",
                (limit,)
            )
        rows = cursor.fetchall()
        for r in rows:
            r["product_image_paths"] = json.loads(r["product_image_paths"] or "[]")
            r["raw_metadata_json"] = json.loads(r["raw_metadata_json"] or "{}")
        return rows


def save_competitor_analysis(analysis_data: Dict[str, Any]) -> str:
    """Save reverse engineering report."""
    analysis_id = analysis_data.get("id") or str(uuid.uuid4())
    triggers_json = json.dumps(analysis_data.get("conversion_triggers", []))
    full_report_json = json.dumps(analysis_data.get("full_gemini_analysis_json", {}))

    with get_db_connection() as conn:
        conn.execute("""
            INSERT OR REPLACE INTO competitor_analyses (
                id, product_id, source_url, media_type, slide_or_scene_count,
                hook_type, hook_text, visual_setting, estimated_creator_demographic,
                conversion_triggers, full_gemini_analysis_json
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            analysis_id,
            analysis_data["product_id"],
            analysis_data["source_url"],
            analysis_data["media_type"],
            analysis_data["slide_or_scene_count"],
            analysis_data["hook_type"],
            analysis_data.get("hook_text"),
            analysis_data.get("visual_setting"),
            analysis_data.get("estimated_creator_demographic"),
            triggers_json,
            full_report_json
        ))
    return analysis_id


def get_competitor_analyses(product_id: str) -> List[Dict[str, Any]]:
    """Retrieve all competitor reverse-engineering analyses for a product."""
    with get_db_connection() as conn:
        cursor = conn.execute(
            "SELECT * FROM competitor_analyses WHERE product_id = ? ORDER BY created_at DESC",
            (product_id,)
        )
        rows = cursor.fetchall()
        for r in rows:
            r["conversion_triggers"] = json.loads(r["conversion_triggers"] or "[]")
            r["full_gemini_analysis_json"] = json.loads(r["full_gemini_analysis_json"] or "{}")
        return rows


def save_campaign(campaign_data: Dict[str, Any]) -> str:
    """Save planned campaign."""
    camp_id = campaign_data.get("id") or str(uuid.uuid4())
    blueprint_json = json.dumps(campaign_data.get("slide_or_scene_blueprint_json", {}))
    prompts_json = json.dumps(campaign_data.get("generation_prompts_json", {}))

    with get_db_connection() as conn:
        conn.execute("""
            INSERT OR REPLACE INTO campaigns (
                id, product_id, recommended_format, selected_format,
                title_hook, slide_or_scene_blueprint_json, generation_prompts_json,
                qa_iterations_count, qa_final_score, status, telegram_message_id,
                public_tiktok_url
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            camp_id,
            campaign_data["product_id"],
            campaign_data["recommended_format"],
            campaign_data["selected_format"],
            campaign_data["title_hook"],
            blueprint_json,
            prompts_json,
            campaign_data.get("qa_iterations_count", 1),
            campaign_data.get("qa_final_score"),
            campaign_data["status"],
            campaign_data.get("telegram_message_id"),
            campaign_data.get("public_tiktok_url")
        ))
    return camp_id


def update_campaign_status(campaign_id: str, status: str, public_url: Optional[str] = None) -> None:
    """Update campaign status and optionally public TikTok URL."""
    with get_db_connection() as conn:
        if public_url:
            conn.execute(
                "UPDATE campaigns SET status = ?, public_tiktok_url = ? WHERE id = ?",
                (status, public_url, campaign_id)
            )
        else:
            conn.execute(
                "UPDATE campaigns SET status = ? WHERE id = ?",
                (status, campaign_id)
            )


def get_campaign(campaign_id: str) -> Optional[Dict[str, Any]]:
    """Retrieve a single campaign with deserialized JSON blueprints."""
    with get_db_connection() as conn:
        cursor = conn.execute("SELECT * FROM campaigns WHERE id = ?", (campaign_id,))
        row = cursor.fetchone()
        if not row:
            return None
        row["slide_or_scene_blueprint_json"] = json.loads(row["slide_or_scene_blueprint_json"] or "{}")
        row["generation_prompts_json"] = json.loads(row["generation_prompts_json"] or "{}")
        return row


def list_campaigns(
    product_id: Optional[str] = None,
    status: Optional[str] = None,
    limit: int = 50
) -> List[Dict[str, Any]]:
    """List campaigns filtered optionally by product_id and/or status."""
    with get_db_connection() as conn:
        if product_id and status:
            cursor = conn.execute(
                "SELECT * FROM campaigns WHERE product_id = ? AND status = ? ORDER BY created_at DESC LIMIT ?",
                (product_id, status, limit)
            )
        elif product_id:
            cursor = conn.execute(
                "SELECT * FROM campaigns WHERE product_id = ? ORDER BY created_at DESC LIMIT ?",
                (product_id, limit)
            )
        elif status:
            cursor = conn.execute(
                "SELECT * FROM campaigns WHERE status = ? ORDER BY created_at DESC LIMIT ?",
                (status, limit)
            )
        else:
            cursor = conn.execute(
                "SELECT * FROM campaigns ORDER BY created_at DESC LIMIT ?",
                (limit,)
            )
        rows = cursor.fetchall()
        for r in rows:
            r["slide_or_scene_blueprint_json"] = json.loads(r["slide_or_scene_blueprint_json"] or "{}")
            r["generation_prompts_json"] = json.loads(r["generation_prompts_json"] or "{}")
        return rows


def get_performance_history(campaign_id: str) -> List[Dict[str, Any]]:
    """Retrieve chronological performance logs for a campaign."""
    with get_db_connection() as conn:
        cursor = conn.execute(
            "SELECT * FROM performance_logs WHERE campaign_id = ? ORDER BY logged_at ASC",
            (campaign_id,)
        )
        return cursor.fetchall()


def save_campaign_asset(asset_data: Dict[str, Any]) -> str:
    """Record an asset generated for a campaign."""
    asset_id = asset_data.get("id") or str(uuid.uuid4())
    with get_db_connection() as conn:
        conn.execute("""
            INSERT OR REPLACE INTO campaign_assets (
                id, campaign_id, asset_type, file_path, sequence_order, qa_score
            ) VALUES (?, ?, ?, ?, ?, ?)
        """, (
            asset_id,
            asset_data["campaign_id"],
            asset_data["asset_type"],
            asset_data["file_path"],
            asset_data.get("sequence_order", 0),
            asset_data.get("qa_score")
        ))
    return asset_id


def get_campaign_assets(campaign_id: str) -> List[Dict[str, Any]]:
    """Get all assets for a given campaign sorted by sequence order."""
    with get_db_connection() as conn:
        cursor = conn.execute(
            "SELECT * FROM campaign_assets WHERE campaign_id = ? ORDER BY sequence_order ASC",
            (campaign_id,)
        )
        return cursor.fetchall()


def log_performance(perf_data: Dict[str, Any]) -> str:
    """Record a checkpoint snapshot for a published campaign."""
    perf_id = perf_data.get("id") or str(uuid.uuid4())
    with get_db_connection() as conn:
        conn.execute("""
            INSERT INTO performance_logs (
                id, campaign_id, checkpoint, views_count, likes_count,
                comments_count, shares_count, saves_count, orders_count,
                commission_earned_eur, capture_source
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            perf_id,
            perf_data["campaign_id"],
            perf_data["checkpoint"],
            int(perf_data.get("views_count", 0)),
            int(perf_data.get("likes_count", 0)),
            int(perf_data.get("comments_count", 0)),
            int(perf_data.get("shares_count", 0)),
            int(perf_data.get("saves_count", 0)),
            int(perf_data.get("orders_count", 0)),
            float(perf_data.get("commission_earned_eur", 0.0)),
            perf_data.get("capture_source", "PUBLIC_SCRAPER")
        ))
    return perf_id


def upsert_learned_rule(rule_data: Dict[str, Any]) -> str:
    """Insert a new rule or update an existing rule's confidence weight."""
    rule_id = rule_data.get("id") or str(uuid.uuid4())
    with get_db_connection() as conn:
        conn.execute("""
            INSERT INTO learned_rules (
                id, rule_category, rule_statement, target_niche,
                format_applicability, confidence_weight, success_count, failure_count
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(id) DO UPDATE SET
                confidence_weight = excluded.confidence_weight,
                success_count = excluded.success_count,
                failure_count = excluded.failure_count,
                last_updated_at = CURRENT_TIMESTAMP
        """, (
            rule_id,
            rule_data["rule_category"],
            rule_data["rule_statement"],
            rule_data.get("target_niche", "GENERAL"),
            rule_data.get("format_applicability", "BOTH"),
            float(rule_data.get("confidence_weight", 1.0)),
            int(rule_data.get("success_count", 0)),
            int(rule_data.get("failure_count", 0))
        ))
    return rule_id


def get_top_learned_rules(niche: Optional[str] = None, limit: int = 10) -> List[Dict[str, Any]]:
    """Retrieve highest confidence learned rules for prompt injection."""
    with get_db_connection() as conn:
        if niche and niche != "GENERAL":
            cursor = conn.execute("""
                SELECT * FROM learned_rules
                WHERE target_niche IN (?, 'GENERAL')
                ORDER BY confidence_weight DESC
                LIMIT ?
            """, (niche, limit))
        else:
            cursor = conn.execute("""
                SELECT * FROM learned_rules
                ORDER BY confidence_weight DESC
                LIMIT ?
            """, (limit,))
        return cursor.fetchall()

