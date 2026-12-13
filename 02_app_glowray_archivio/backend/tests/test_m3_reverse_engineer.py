"""Automated Tests for Module 1 (Playbook RAG) & Module 3 (Reverse-Engineering Competitor).

Tests:
1. TikTok `#__UNIVERSAL_DATA_FOR_REHYDRATION__` HTML parser for `/photo/` carousels (unwatermarked CDN URLs)
   and `/video/` streams + compact engagement count parsing ('142.5K', '1.2M').
2. Local Knowledge Base guide ingestion + Seed Playbook + RAG context retrieval.
3. Full Competitor Carousel ingestion, pixel-level lighting/structure analysis, and SQLite persistence.
4. Creator Profile multi-post audit (`summarize_creator_profile`).
"""

import json
import tempfile
from pathlib import Path
from PIL import Image
import pytest

from backend.core import schemas
from backend.core.database import get_competitor_analyses, init_db, save_product
from backend.modules.m1_knowledge_base.playbook_ingestor import playbook_ingestor
from backend.modules.m3_reverse_engineer.dual_downloader import (
     dual_downloader,
    parse_compact_count,
)
from backend.modules.m3_reverse_engineer.multimodal_analyzer import multimodal_analyzer


def test_parse_compact_counts_and_rehydration_photo_carousel():
    """Verify exact extraction of unwatermarked slide CDN URLs from TikTok's JSON state."""
    assert parse_compact_count("14.5K") == 14500
    assert parse_compact_count("1.2M") == 1200000
    assert parse_compact_count(840) == 840

    mock_rehydration_html = """
    <html><head></head><body>
    <script id="__UNIVERSAL_DATA_FOR_REHYDRATION__" type="application/json">
    {
      "__DEFAULT_SCOPE__": {
        "webapp.video-detail": {
          "itemInfo": {
            "itemStruct": {
              "desc": "7 giorni di allenamento, 7 outfit palestra invernali #tiktokshopitalia #gym",
              "author": {"uniqueId": "marco.gymfit"},
              "music": {"title": "Gym Phonk 2026"},
              "stats": {
                "playCount": 185400,
                "diggCount": 11200,
                "commentCount": 340,
                "shareCount": 490,
                "collectCount": 6200
              },
              "image_post_info": {
                "images": [
                  {"display_image": {"url_list": ["https://p16-sign.tiktokcdn.com/slide1_clean.jpeg"]}},
                  {"display_image": {"url_list": ["https://p16-sign.tiktokcdn.com/slide2_clean.jpeg"]}},
                  {"display_image": {"url_list": ["https://p16-sign.tiktokcdn.com/slide3_clean.jpeg"]}}
                ]
              }
            }
          }
        }
      }
    }
    </script>
    </body></html>
    """
    parsed = dual_downloader.parse_rehydration_payload(mock_rehydration_html)
    assert parsed["media_type"] == schemas.MediaType.PHOTO_CAROUSEL
    assert len(parsed["slide_urls"]) == 3
    assert parsed["slide_urls"][0] == "https://p16-sign.tiktokcdn.com/slide1_clean.jpeg"
    assert parsed["author_handle"] == "marco.gymfit"
    assert parsed["views_count"] == 185400
    assert parsed["saves_count"] == 6200


def test_playbook_seed_and_local_guide_ingestion():
    """Verify curated playbook seeding and custom guide ingestion into ChromaDB."""
    init_db()
    seeded = playbook_ingestor.ensure_seed_playbook()
    assert seeded >= 5

    with tempfile.TemporaryDirectory() as tmp_kb:
        guide_file = Path(tmp_kb) / "strategia_abbronzatura_tiktok.md"
        guide_file.write_text(
            "# Strategia Virale App Estate\n"
            "- Mostra sempre un errore comune sui raggi UV nella prima slide senza loghi commerciali.\n"
            "- Inserisci la schermata reale dell'app su iPhone solo dopo aver spiegato il perché ti scotti.\n",
            encoding="utf-8",
        )
        chunks = playbook_ingestor.ingest_local_documents(directory=Path(tmp_kb))
        assert chunks >= 2

    rules = playbook_ingestor.retrieve_context_for_campaign(
        query="app abbronzatura indice UV errori scottature",
        niche="MOBILE_APP_TANNING",
        top_k=4,
    )
    assert len(rules) >= 2
    assert any("UV" in r or "Slide" in r or "app" in r.lower() for r in rules)


@pytest.mark.asyncio
async def test_competitor_carousel_reverse_engineering_and_profile_audit():
    """Simulate downloading a 6-slide competitor carousel, analyzing pixels/hooks, and auditing a profile."""
    init_db()
    prod_id = "prod-comp-hoodie-01"
    save_product({
        "id": prod_id,
        "source_type": "DIRECT_LINK",
        "product_name": "Felpa Gym Heavyweight",
        "category": "CLOTHING_GYM",
        "shop_url": "https://shop.tiktok.com/p/hoodie",
        "price_eur": 34.90,
        "commission_pct": 20.0,
        "net_profit_per_sale": 6.98,
        "target_sales_for_100eur": 15,
        "est_views_needed": 15000,
        "ai_feasibility_score": 9.4,
        "feasibility_category": "WEARABLE_SIMPLE",
        "status": "APPROVED",
        "verdict_explanation": "Approvato.",
        "product_image_paths": [],
    })

    with tempfile.TemporaryDirectory() as tmp_comp_dir:
        for idx in range(1, 7):
            im = Image.new("RGB", (1080, 1920), (215 - idx * 10, 180 - idx * 8, 150))
            im.save(Path(tmp_comp_dir) / f"comp_slide_{idx}.jpg", quality=90)

        analysis = await multimodal_analyzer.download_and_analyze(
            url_or_path=tmp_comp_dir,
            product_id=prod_id,
            custom_caption_hint="7 outfit per la mia settimana in palestra d'inverno #gym #felpa",
        )
        assert analysis.media_type == schemas.MediaType.PHOTO_CAROUSEL
        assert analysis.slide_or_scene_count == 6
        assert analysis.hook_type == schemas.HookType.DAY_BY_DAY_OUTFIT
        assert len(analysis.slides_breakdown) == 6

        saved_rows = get_competitor_analyses(prod_id)
        assert len(saved_rows) >= 1
        assert saved_rows[0]["slide_or_scene_count"] == 6

        summary = multimodal_analyzer.summarize_creator_profile(
            profile_handle="@glowray.app",
            analyses=[analysis],
            views_per_post=[42800],
        )
        assert summary.posts_analyzed == 1
        assert summary.avg_views == 42800.0
        assert len(summary.next_content_recommendations) >= 1
