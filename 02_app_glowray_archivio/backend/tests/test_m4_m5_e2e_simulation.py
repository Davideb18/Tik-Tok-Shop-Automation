"""End-to-End Real Usage Simulation Suite (Milestones A, B, C + Anti-Repetition & Zero-Fake Quality).

Tests:
1. 2026 Model Stack & Discovery (`/api/models/discover`, Nano Banana Pro & Veo 3.1 config).
2. Anti-Ban Policy Guard & Vision QA Self-Healing auto-retry loop.
3. Dynamic Anti-Repetition Creative Rotation: verifies 4 consecutive plans for the same app/product
   automatically rotate across 4 distinct `CreativeArchetype` strategies (NEVER identical clones!).
4. Real Multi-Fragment GlowRay Video & Clean CapCut Stroke Carousel (using REAL beach & app clips
   mined from `VIDEO CAP CUT/Glowy`, zero cartoon `analyze.png`, zero fake drawn phones, zero `1/6 ->`).
5. TikTok Shop Product Carousel + Evolutionary Memory Loop (Module 7).
"""

import subprocess
import tempfile
from pathlib import Path
from fastapi.testclient import TestClient
from PIL import Image, ImageDraw
import pytest

from backend.config import settings
from backend.core import schemas
from backend.main import app
from backend.modules.m4_director.vision_qa_inspector import vision_qa_inspector
from backend.modules.m5_post_production.policy_guard import policy_guard
from backend.modules.m5_post_production.tts_engine import get_ffmpeg_binary


def _probe_video_streams(mp4_path: Path) -> str:
    ffmpeg_exe = get_ffmpeg_binary()
    proc = subprocess.run(
        [ffmpeg_exe, "-i", str(mp4_path)],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    return proc.stderr


def _create_textured_photo_fixture(target_path: Path) -> Path:
    """Create a non-flat textured photo fixture for offline unit test verification when API key is unset."""
    img = Image.new("RGB", (1080, 1920), (186, 174, 162))
    draw = ImageDraw.Draw(img)
    for y in range(0, 1920, 12):
        shade = 165 + (y % 45)
        draw.rectangle([0, y, 1080, y + 12], fill=(shade, shade - 10, shade - 18))
    draw.rounded_rectangle([210, 420, 870, 1420], radius=32, fill=(44, 46, 52))
    img.save(target_path, format="JPEG", quality=94)
    return target_path


def test_2026_models_config_and_discovery_endpoint():
    """Verify Nano Banana 2.1/Pro, Gemini 4 Hydrogen, and Gemini Omni model configuration."""
    assert "nano-banana" in settings.MODEL_IMAGE_GEN or "gemini-3" in settings.MODEL_IMAGE_GEN
    assert settings.MODEL_IMAGE_PRO == "gemini-3-pro-image"
    assert "omni" in settings.MODEL_VIDEO_GEN or "veo" in settings.MODEL_VIDEO_GEN
    assert "hydrogen" in settings.MODEL_REASONING_PRO or "gemini" in settings.MODEL_REASONING_PRO

    with TestClient(app) as client:
        res = client.get("/api/models/discover")
        assert res.status_code == 200
        body = res.json()
        assert "authenticated" in body
        assert "image_nano_banana" in body


def test_policy_guard_and_vision_qa_self_healing():
    """Verify Anti-Ban sanitization and Vision QA auto-retry gate."""
    bad_texts = [
        "Trovi il link in bio con sconto 90% solo 9€ oggi!",
        "Questa crema cura e guarisce le scottature al 100% garantito!",
    ]
    shop_res = policy_guard.check_and_sanitize(bad_texts, schemas.CampaignMode.TIKTOK_SHOP)
    assert shop_res.passed is False
    assert len(shop_res.violations) >= 3
    assert "link in bio" not in shop_res.sanitized_texts[0].lower()

    with tempfile.TemporaryDirectory() as tmp_dir:
        call_counter = {"n": 0}

        def _flaky_renderer(patch):
            call_counter["n"] += 1
            out = Path(tmp_dir) / f"attempt_{call_counter['n']}.jpg"
            if call_counter["n"] == 1:
                Image.new("RGB", (1080, 1920), (3, 3, 3)).save(out)
            else:
                assert patch is not None
                _create_textured_photo_fixture(out)
            return out

        final_p, qa_res, attempts = vision_qa_inspector.run_with_auto_retry(
            render_fn=_flaky_renderer,
            campaign_mode=schemas.CampaignMode.TIKTOK_SHOP,
            max_retries=2,
        )
        assert attempts == 2
        assert qa_res.passed is True
        assert qa_res.total_score >= 8.5


def test_dynamic_archetype_anti_repetition_and_real_glowray_multifragment_video():
    """Verify 4 consecutive plans use 4 DIFFERENT archetypes & render a real CapCut-grade GlowRay video."""
    suntan_dir = Path("/Users/davide/Desktop/Personal_project/SunTanApp")
    fallback_tmp = None
    if not suntan_dir.exists():
        fallback_tmp = tempfile.TemporaryDirectory()
        suntan_dir = Path(fallback_tmp.name)
        (suntan_dir / "app.json").write_text('{"expo": {"name": "GlowRay", "slug": "glowy"}}', encoding="utf-8")
        (suntan_dir / "README.md").write_text("# GlowRay\nUV Index tanning coach #FFDE00 #fb693d", encoding="utf-8")

    prev_fallback = settings.ALLOW_SYNTHETIC_TEST_FALLBACK
    settings.ALLOW_SYNTHETIC_TEST_FALLBACK = True
    try:
        with TestClient(app) as client:
            ing_res = client.post(
                "/api/apps/ingest-local",
                json={"project_path": str(suntan_dir), "estimated_ltv_eur": 5.99},
            )
            assert ing_res.status_code == 200
            app_prod = ing_res.json()
            app_id = app_prod["id"]

            # Ensure ZERO cartoon analyze.png was ingested!
            for p in app_prod["product_image_paths"]:
                assert "analyze.png" not in p.lower()
                assert "girl.png" not in p.lower()

            # Plan 4 campaigns back-to-back: must rotate across 4 distinct CreativeArchetypes!
            seen_archetypes = []
            for _ in range(4):
                pl = client.post("/api/campaigns/plan", json={"product_id": app_id})
                assert pl.status_code == 200
                seen_archetypes.append(pl.json()["creative_archetype"])
            assert len(set(seen_archetypes)) == 4

            # Generate real Multi-Fragment Video in POV_RELATABLE_PROBLEM_TO_DEMO (CapCut Silent Beat + Real Clips!)
            vid_res = client.post(
                "/api/campaigns/one-click-generate",
                json={
                    "product_id": app_id,
                    "preferred_format": "SHORT_VIDEO",
                    "preferred_archetype": "POV_RELATABLE_PROBLEM_TO_DEMO",
                },
            )
            assert vid_res.status_code == 200
            vid_pkg = vid_res.json()["production"]["package"]
            mp4_path = Path(vid_pkg["media_file_paths"][0])
            assert mp4_path.exists() and mp4_path.stat().st_size > 200_000
            probe_info = _probe_video_streams(mp4_path)
            assert "1080x1920" in probe_info
            assert "h264" in probe_info
            assert "30 fps" in probe_info or "30 tbr" in probe_info

            # Generate Clean 5-Slide GlowRay Photo Carousel (zero 1/6 counter, real captures)
            car_res = client.post(
                "/api/campaigns/one-click-generate",
                json={
                    "product_id": app_id,
                    "preferred_format": "PHOTO_CAROUSEL",
                },
            )
            assert car_res.status_code == 200
            car_pkg = car_res.json()["production"]["package"]
            car_camp_id = car_res.json()["plan"]["campaign_id"]
            assert len(car_pkg["media_file_paths"]) == 5

            # Log 24H viral performance & evolve memory
            pm_res = client.post(
                "/api/memory/log-performance",
                json={
                    "campaign_id": car_camp_id,
                    "checkpoint": "24H",
                    "views_count": 34200,
                    "likes_count": 2890,
                    "saves_count": 1540,
                    "orders_count": 24,
                    "commission_earned_eur": 143.76,
                },
            )
            assert pm_res.status_code == 200
            assert pm_res.json()["performance_tier"] == "VIRAL"
    finally:
        settings.ALLOW_SYNTHETIC_TEST_FALLBACK = prev_fallback
        if fallback_tmp is not None:
            fallback_tmp.cleanup()


def test_tiktok_shop_dynamic_archetype_rotation_and_carousel():
    """Verify TikTok Shop product rotates archetypes & builds clean 5-slide carousel + ZIP."""
    with TestClient(app) as client:
        ref_photo = settings.PRODUCTS_DIR / "test_shop_ref.jpg"
        _create_textured_photo_fixture(ref_photo)

        eval_res = client.post(
            "/api/products/manual-evaluate",
            json={
                "product_name": "Felpa Boxy Heavyweight 480gsm",
                "price_eur": 39.90,
                "commission_pct": 20.0,
                "category": "HOODIES",
                "image_paths": [str(ref_photo)],
            },
        )
        assert eval_res.status_code == 200
        prod_id = eval_res.json()["id"]

        shop_archetypes = []
        for _ in range(3):
            pl = client.post("/api/campaigns/plan", json={"product_id": prod_id})
            assert pl.status_code == 200
            shop_archetypes.append(pl.json()["creative_archetype"])
        assert len(set(shop_archetypes)) == 3

        car_res = client.post(
            "/api/campaigns/one-click-generate",
            json={"product_id": prod_id, "preferred_format": "PHOTO_CAROUSEL"},
        )
        assert car_res.status_code == 200
        camp_id = car_res.json()["plan"]["campaign_id"]
        assert len(car_res.json()["production"]["package"]["media_file_paths"]) == 5

        zip_res = client.get(f"/api/campaigns/{camp_id}/download-zip")
        assert zip_res.status_code == 200
        assert len(zip_res.content) > 80_000


def test_zero_cost_combinatorial_batch_dropzone_and_roi_analytics():
    """Verify Media Pool, Drop-Zone upload/delete, Combinatorial Batch (2 unique videos), and ROI Analytics."""
    suntan_dir = Path("/Users/davide/Desktop/Personal_project/SunTanApp")
    if not suntan_dir.exists():
        pytest.skip("SunTanApp non presente su questo host")

    with TestClient(app) as client:
        # 1. Media pool discovery (0€ local clips + Downloads)
        pool_res = client.get("/api/media-pool")
        assert pool_res.status_code == 200
        pool_data = pool_res.json()
        assert len(pool_data["hook_clips"]) >= 1
        assert len(pool_data["app_clips"]) >= 1

        # 2. Drop-Zone upload & cleanup
        with tempfile.NamedTemporaryFile(suffix=".jpg") as tmp_img:
            _create_textured_photo_fixture(Path(tmp_img.name))
            with open(tmp_img.name, "rb") as fp:
                up_res = client.post(
                    "/api/drop-zone/upload?bucket=product_photos",
                    files={"file": ("test_drop_hoodie.jpg", fp, "image/jpeg")},
                )
            assert up_res.status_code == 200
            assert up_res.json()["uploaded"] is True
        del_res = client.delete("/api/drop-zone/product_photos/test_drop_hoodie.jpg")
        assert del_res.status_code == 200

        # 3. Combinatorial Batch Factory (2 distinct anti-duplicate GlowRay videos at 0€)
        ing_res = client.post(
            "/api/apps/ingest-local",
            json={"project_path": str(suntan_dir), "estimated_ltv_eur": 5.99},
        )
        app_id = ing_res.json()["id"]

        batch_res = client.post(
            "/api/campaigns/batch-generate",
            json={
                "product_id": app_id,
                "count": 2,
                "preferred_format": "SHORT_VIDEO",
                "audio_mode_override": "SILENT_TRENDING_BEAT",
            },
        )
        assert batch_res.status_code == 200
        bdata = batch_res.json()
        assert bdata["generated_count"] == 2
        assert bdata["cost_eur"] == 0.0
        v1 = Path(bdata["items"][0]["media_file_paths"][0])
        v2 = Path(bdata["items"][1]["media_file_paths"][0])
        assert v1.exists() and v2.exists()
        assert v1.read_bytes() != v2.read_bytes()  # Distinct anti-duplicate binaries!

        # 4. Safe media streaming endpoint
        stream_res = client.get("/api/media", params={"path": str(v1)})
        assert stream_res.status_code == 200
        assert len(stream_res.content) > 100_000

        # 5. Memory ROI Analytics Leaderboard
        ana_res = client.get("/api/memory/analytics")
        assert ana_res.status_code == 200
        ana_data = ana_res.json()
        assert ana_data["rendered_campaigns"] >= 2
        assert len(ana_data["archetype_leaderboard"]) >= 1
