"""Automated Test Suite for Module 2: Product Hunter & Devil's Advocate.

Tests:
1. Morphological Feasibility Matrix (Wearables vs Mechanical vs Forbidden)
2. Devil's Advocate Unit Economics & Cynical Verdicts
3. Proxy Metrics Commercial Velocity Scoring (0€ Kalodata/FastMoss alternative)
4. Direct Input Evaluator & SQLite Persistence
5. FastAPI REST API endpoints for Product Evaluation & Filtering
"""

import pytest
from fastapi.testclient import TestClient

from backend.core import schemas
from backend.main import app
from backend.modules.m2_product_hunter.feasibility_matrix import feasibility_matrix
from backend.modules.m2_product_hunter.devils_advocate import devils_advocate
from backend.modules.m2_product_hunter.direct_input import direct_parser
from backend.modules.m2_product_hunter.auto_hunter import auto_hunter


def test_feasibility_matrix_scoring():
    """Verify morphological AI risk scoring for various physical product archetypes."""
    # 1. Abbigliamento / Wearable (Ideale per Caroselli e Mirror Selfie)
    score_gym, cat_gym, reasons_gym = feasibility_matrix.evaluate(
        product_name="Completo Palestra Seamless Leggings e Top",
        category="CLOTHING_GYM"
    )
    assert score_gym >= 8.5
    assert cat_gym == schemas.FeasibilityCategory.WEARABLE_SIMPLE

    score_hoodie, cat_hoodie, _ = feasibility_matrix.evaluate(
        product_name="Felpa Heavyweight Oversized con Cappuccio Invernale",
        category="HOODIES"
    )
    assert score_hoodie >= 9.0
    assert cat_hoodie == schemas.FeasibilityCategory.WEARABLE_SIMPLE

    # 2. Decorazione Estetica / Casa
    score_home, cat_home, _ = feasibility_matrix.evaluate(
        product_name="Coperta Morbida in Pile per Divano",
        category="HOME_DECOR"
    )
    assert score_home >= 8.0
    assert cat_home == schemas.FeasibilityCategory.HOME_AESTHETIC

    # 3. Meccanica Complessa / Elettronica (Alto rischio allucinazione visiva)
    score_drone, cat_mech, reasons_mech = feasibility_matrix.evaluate(
        product_name="Mini Drone 4K con Telecamera Stabilizzata e Display",
        category="ELECTRONICS"
    )
    assert score_drone <= 5.0
    assert cat_mech == schemas.FeasibilityCategory.COMPLEX_MECHANICAL
    assert any("complessità visiva" in r for r in reasons_mech)

    # 4. Categoria Vietata / Ban Policy TikTok Shop
    score_bad, cat_bad, reasons_bad = feasibility_matrix.evaluate(
        product_name="Gommose Dimagranti e Drenanti Brucia Grassi",
        category="SUPPLEMENTS"
    )
    assert score_bad <= 2.0
    assert cat_bad == schemas.FeasibilityCategory.FORBIDDEN_CATEGORY
    assert any("ban TikTok Shop" in r for r in reasons_bad)


def test_devils_advocate_unit_economics():
    """Verify cynical math: approve high margin/simple products, reject low margin/high risk."""
    # Test 1: Prodotto Eccellente (Felpa 34.99€, commissione 20% = 7.00€ netto)
    verdict_approved = devils_advocate.evaluate_product(
        product_name="Felpa Oversized Palestra Streetwear",
        price_eur=34.99,
        commission_pct=20.0,
        category="CLOTHING_GYM"
    )
    assert verdict_approved.status == schemas.ProductStatus.APPROVED
    assert verdict_approved.net_profit_per_sale == 7.00
    assert verdict_approved.target_sales_for_goal <= 15
    assert "APPROVATO" in verdict_approved.verdict_explanation

    # Test 2: Margine da fame (Cover cellulare 4.99€ con 10% commissione = 0.50€ netto)
    verdict_rejected_margin = devils_advocate.evaluate_product(
        product_name="Cover Silicone Trasparente",
        price_eur=4.99,
        commission_pct=10.0,
        category="ACCESSORIES"
    )
    assert verdict_rejected_margin.status == schemas.ProductStatus.REJECTED
    assert verdict_rejected_margin.net_profit_per_sale == 0.50
    assert "Margine da fame" in verdict_rejected_margin.verdict_explanation

    # Test 3: Categoria vietata
    verdict_forbidden = devils_advocate.evaluate_product(
        product_name="Pillola Drenante Detox Naturale",
        price_eur=29.99,
        commission_pct=25.0,
        category="SUPPLEMENTS"
    )
    assert verdict_forbidden.status == schemas.ProductStatus.REJECTED
    assert "rischio policy" in verdict_forbidden.verdict_explanation

    # Test 4: Meccanica complessa scartata per rischio IA
    verdict_mech = devils_advocate.evaluate_product(
        product_name="Smartwatch con Display Oled e Sensore Cardiaco",
        price_eur=49.99,
        commission_pct=15.0,
        category="ELECTRONICS"
    )
    assert verdict_mech.status == schemas.ProductStatus.REJECTED
    assert "fattibilità ia insufficiente" in verdict_mech.verdict_explanation.lower()


def test_proxy_metrics_scoring():
    """Verify proxy metrics engine calculates viral commercial buyer-intent score."""
    metrics = auto_hunter.calculate_proxy_metrics(
        views=60000,
        likes=3500,
        comments=200,
        saves=1800,  # 3% saves-to-views ratio (altissimo)
        comment_samples=["prezzo?", "dove lo trovo?", "link nel carrello", "ordinato ieri"]
    )
    assert metrics.saves_to_views_ratio == 0.03
    assert metrics.commercial_velocity_score >= 6.0
    assert metrics.buy_intent_comment_score > 5.0


def test_direct_parser_manual_evaluation():
    """Verify direct parser creates product record and persists to SQLite."""
    prod = direct_parser.parse_and_evaluate_manual(
        product_name="Felpa Invernale Calda Foderata",
        price_eur=39.99,
        commission_pct=18.0,
        category="HOODIES",
        shop_url="https://shop.tiktok.com/p/test-hoodie"
    )
    assert prod.id != ""
    assert prod.net_profit_per_sale == 7.20
    assert prod.status == schemas.ProductStatus.APPROVED
    assert prod.target_sales_for_100eur == 14


def test_fastapi_product_endpoints():
    """Test REST API routes for product evaluation and retrieval."""
    client = TestClient(app)

    # 1. Manual evaluate endpoint
    res = client.post("/api/products/manual-evaluate", json={
        "product_name": "Completo Leggings Palestra High Waist",
        "price_eur": 28.50,
        "commission_pct": 22.0,
        "category": "CLOTHING_GYM"
    })
    assert res.status_code == 200
    data = res.json()
    assert data["product_name"] == "Completo Leggings Palestra High Waist"
    assert data["status"] == "APPROVED"
    assert data["net_profit_per_sale"] == 6.27
    prod_id = data["id"]

    # 2. Get single product endpoint
    get_res = client.get(f"/api/products/{prod_id}")
    assert get_res.status_code == 200
    assert get_res.json()["id"] == prod_id

    # 3. List products endpoint with filter
    list_res = client.get("/api/products?status=APPROVED")
    assert list_res.status_code == 200
    items = list_res.json()
    assert len(items) >= 1
    assert all(item["status"] == "APPROVED" for item in items)
