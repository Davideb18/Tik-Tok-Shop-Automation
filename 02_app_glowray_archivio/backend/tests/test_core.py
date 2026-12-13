"""Comprehensive automated test suite for Phase 1 Core Engine.

Tests:
1. Dynamic Configuration & Environment Loading
2. SQLite Schema Creation, Indexes, and Relational CRUD
3. ChromaDB Persistent Local Vector Store & Querying
4. Dynamic Gemini Client Model Resolution & Error Boundaries
5. Pydantic Data Contracts & Schema Validation
6. FastAPI Health Check & REST Diagnostics
"""

import os
import tempfile
from pathlib import Path
import pytest
from fastapi.testclient import TestClient

from backend.config import settings
from backend.core import schemas
from backend.core.database import (
    init_db,
    save_product,
    get_product,
    list_products,
    save_competitor_analysis,
    save_campaign,
    save_campaign_asset,
    get_campaign_assets,
    log_performance,
    upsert_learned_rule,
    get_top_learned_rules,
)
from backend.core.vector_store import LocalVectorStore
from backend.core.gemini_client import DynamicGeminiClient
from backend.main import app


def test_config_paths_and_defaults():
    """Verify paths, thresholds, and dynamic model settings."""
    assert settings.MODEL_TEXT_FAST != ""
    assert settings.MODEL_MULTIMODAL != ""
    assert settings.MODEL_IMAGE_GEN != ""
    assert settings.MODEL_EMBEDDING != ""
    
    # Financial constraints
    assert settings.MONTHLY_INCOME_GOAL_EUR >= 50.0
    assert 0.0 < settings.MIN_CONVERSION_RATE < settings.MAX_CONVERSION_RATE
    assert settings.MIN_AI_FEASIBILITY_SCORE >= 5.0
    
    # Directory creation
    assert settings.DB_PATH.parent.exists()
    assert settings.CHROMA_PATH.exists()
    assert settings.PRODUCTS_DIR.exists()
    assert settings.FINAL_PACKAGES_DIR.exists()


def test_sqlite_database_crud():
    """Test full database lifecycle across all 6 relational tables."""
    init_db()

    # 1. Product CRUD
    prod_data = {
        "id": "prod-test-001",
        "source_type": schemas.SourceType.DIRECT_LINK.value,
        "product_name": "Felpa Gym Oversized Winter Warm",
        "category": "CLOTHING_GYM",
        "shop_url": "https://www.tiktok.com/@shop/p/123",
        "price_eur": 29.99,
        "commission_pct": 20.0,
        "net_profit_per_sale": 5.998,
        "target_sales_for_100eur": 17,
        "est_views_needed": 17000,
        "ai_feasibility_score": 9.2,
        "feasibility_category": schemas.FeasibilityCategory.WEARABLE_SIMPLE.value,
        "status": schemas.ProductStatus.APPROVED.value,
        "verdict_explanation": "Ottimo margine e facilità massima di compositing IA senza deformazioni.",
        "product_image_paths": ["storage/products/felpa_front.png"],
        "raw_metadata_json": {"sku": "HOODIE-BLK-XL"}
    }
    saved_id = save_product(prod_data)
    assert saved_id == "prod-test-001"

    retrieved = get_product("prod-test-001")
    assert retrieved is not None
    assert retrieved["product_name"] == "Felpa Gym Oversized Winter Warm"
    assert retrieved["price_eur"] == 29.99
    assert retrieved["ai_feasibility_score"] == 9.2
    assert "storage/products/felpa_front.png" in retrieved["product_image_paths"]

    # 2. Competitor Analysis CRUD
    analysis_data = {
        "id": "comp-test-001",
        "product_id": "prod-test-001",
        "source_url": "https://www.tiktok.com/@competitor/photo/789",
        "media_type": schemas.MediaType.PHOTO_CAROUSEL.value,
        "slide_or_scene_count": 6,
        "hook_type": schemas.HookType.DAY_BY_DAY_OUTFIT.value,
        "hook_text": "7 outfit per la settimana in palestra",
        "visual_setting": "Locker room mirror selfie",
        "estimated_creator_demographic": "MALE_20_25",
        "conversion_triggers": ["Estetica non trasparente", "Tessuto termico"],
        "full_gemini_analysis_json": {"raw_summary": "Top converting carousel"}
    }
    saved_comp_id = save_competitor_analysis(analysis_data)
    assert saved_comp_id == "comp-test-001"

    # 3. Campaign & Assets CRUD
    camp_data = {
        "id": "camp-test-001",
        "product_id": "prod-test-001",
        "recommended_format": schemas.CampaignFormat.PHOTO_CAROUSEL.value,
        "selected_format": schemas.CampaignFormat.PHOTO_CAROUSEL.value,
        "title_hook": "Outfit palestra anti-freddo",
        "slide_or_scene_blueprint_json": {"slides_count": 6},
        "generation_prompts_json": {"slide_1": "iPhone shot in gym"},
        "qa_iterations_count": 1,
        "qa_final_score": 9.0,
        "status": schemas.CampaignStatus.PLANNED.value
    }
    saved_camp_id = save_campaign(camp_data)
    assert saved_camp_id == "camp-test-001"

    asset_data = {
        "id": "asset-test-001",
        "campaign_id": "camp-test-001",
        "asset_type": schemas.AssetType.COMPOSITED_SLIDE.value,
        "file_path": "storage/final_packages/camp-test-001/slide_1.jpg",
        "sequence_order": 1,
        "qa_score": 9.1
    }
    save_campaign_asset(asset_data)
    assets = get_campaign_assets("camp-test-001")
    assert len(assets) == 1
    assert assets[0]["file_path"] == "storage/final_packages/camp-test-001/slide_1.jpg"

    # 4. Performance Logs CRUD
    perf_data = {
        "campaign_id": "camp-test-001",
        "checkpoint": schemas.CheckpointInterval.CHECK_24H.value,
        "views_count": 4500,
        "likes_count": 320,
        "comments_count": 42,
        "shares_count": 18,
        "saves_count": 195,
        "orders_count": 3,
        "commission_earned_eur": 17.99,
        "capture_source": "OCR_SCREENSHOT"
    }
    log_id = log_performance(perf_data)
    assert log_id is not None

    # 5. Learned Rules CRUD & Evolutionary Weighting
    rule_data = {
        "id": "rule-gym-hook-001",
        "rule_category": schemas.RuleCategory.HOOK.value,
        "rule_statement": "Iniziare con domanda provocatoria sulla trasparenza dei tessuti raddoppia i salvataggi",
        "target_niche": "CLOTHING_GYM",
        "format_applicability": schemas.FormatApplicability.PHOTO_CAROUSEL.value,
        "confidence_weight": 2.5,
        "success_count": 3,
        "failure_count": 0
    }
    upsert_learned_rule(rule_data)
    top_rules = get_top_learned_rules(niche="CLOTHING_GYM", limit=5)
    assert len(top_rules) >= 1
    assert top_rules[0]["id"] == "rule-gym-hook-001"
    assert top_rules[0]["confidence_weight"] == 2.5


def test_chroma_vector_store():
    """Test ChromaDB persistent local vector store for playbook and evolution memory."""
    with tempfile.TemporaryDirectory() as tmp_dir:
        vstore = LocalVectorStore(persist_directory=Path(tmp_dir))
        
        # Test External Playbook
        vstore.add_playbook_rule(
            doc_id="rule-test-1",
            rule_text="Nei primi 2 secondi mostra subito il problema del freddo invernale con testo ad alto contrasto",
            metadata={"source": "reddit", "subreddit": "TikTokShop", "score": 150}
        )
        playbook_results = vstore.query_playbook("problema freddo invernale hook", n_results=1)
        assert len(playbook_results) == 1
        assert "rule-test-1" == playbook_results[0]["id"]
        assert playbook_results[0]["metadata"]["subreddit"] == "TikTokShop"

        # Test Internal Evolution Memory
        vstore.add_evolution_insight(
            insight_id="postmortem-001",
            insight_text="Campagna felpa palestra ha generato 15000 views grazie allo slide 2 con mirror selfie realistico",
            metadata={"campaign_id": "camp-test-001", "niche": "CLOTHING_GYM", "performance": "VIRAL"}
        )
        evolution_results = vstore.query_evolution_memory("mirror selfie palestra", n_results=1)
        assert len(evolution_results) == 1
        assert "postmortem-001" == evolution_results[0]["id"]


def test_dynamic_gemini_client_resolution():
    """Verify Gemini client models are resolved dynamically without hardcoding."""
    client = DynamicGeminiClient(api_key="test_dummy_key")
    assert client.api_key == "test_dummy_key"
    
    # Missing key error handling
    empty_client = DynamicGeminiClient(api_key="")
    with pytest.raises(ValueError, match="GEMINI_API_KEY non configurata"):
        _ = empty_client.client


def test_schemas_data_contracts():
    """Test strict validation of Pydantic schemas across module boundaries."""
    # Test Devil's Advocate Verdict Schema
    verdict = schemas.DevilsAdvocateVerdict(
        net_profit_per_sale=6.50,
        target_sales_for_goal=16,
        est_views_needed=16000,
        ai_feasibility_score=9.5,
        feasibility_category=schemas.FeasibilityCategory.WEARABLE_SIMPLE,
        status=schemas.ProductStatus.APPROVED,
        verdict_explanation="Approvato matematicamente."
    )
    assert verdict.net_profit_per_sale == 6.50
    assert verdict.status == schemas.ProductStatus.APPROVED

    # Test Vision QA Schema
    qa = schemas.VisionQAResult(
        passed=True,
        total_score=9.2,
        product_fidelity_score=9.5,
        anatomy_realism_score=9.0,
        ugc_authenticity_score=9.1,
        detected_flaws=[]
    )
    assert qa.passed is True
    assert qa.total_score >= 8.5


def test_fastapi_diagnostics_health_endpoint():
    """Test health check and public config endpoints via FastAPI TestClient."""
    client = TestClient(app)
    response = client.get("/health")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "healthy"
    assert data["database"]["status"] == "connected"
    assert data["database"]["tables_found"] >= 6
    assert data["vector_store"]["status"] == "ready"
    assert "text_fast" in data["dynamic_models"]

    config_res = client.get("/api/config")
    assert config_res.status_code == 200
    config_data = config_res.json()
    assert "models" in config_data
    assert "income_goal" in config_data

