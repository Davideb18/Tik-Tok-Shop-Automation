"""FastAPI Application Entrypoint for TikTok Shop & App Growth Automation Engine.

Exposes REST APIs for all 7 Agentic Modules:
- Diagnostics & Config (`/health`, `/api/config`)
- M1: Knowledge Base & Reddit Playbook RAG (`/api/playbook/*`)
- M2: Product Hunter, App Project Ingestor & Devil's Advocate (`/api/products/*`, `/api/apps/*`)
- M3: Competitor & Creator Profile Reverse Engineering (`/api/competitors/*`, `/api/profiles/*`)
- M4 & M5: Autonomous Director, Vision QA, Carousels & Multi-Scene Video (`/api/campaigns/*`)
- M6: Anti-Shadowban Delivery Packager & Telegram (`/api/campaigns/{id}/download-zip`, `/deliver-telegram`)
- M7: Continuous Memory & Post-Mortem Evolution (`/api/memory/*`)
"""

from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any, Dict, List, Optional
import json
import shutil
import uuid
from fastapi import FastAPI, File, HTTPException, Query, UploadFile, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from pydantic import BaseModel

from backend.config import settings
from backend.core import schemas
from backend.core.database import (
    get_campaign,
    get_campaign_assets,
    get_competitor_analyses,
    get_db_connection,
    get_performance_history,
    get_product,
    get_top_learned_rules,
    init_db,
    list_campaigns,
    list_products,
)
from backend.core.vector_store import vector_store
from backend.core.model_discovery import discover_account_models
from backend.modules.m1_knowledge_base.playbook_ingestor import playbook_ingestor
from backend.modules.m2_product_hunter.app_ingestor import app_project_ingestor
from backend.modules.m2_product_hunter.auto_hunter import auto_hunter
from backend.modules.m2_product_hunter.direct_input import direct_parser
from backend.modules.m3_reverse_engineer.dual_downloader import dual_downloader
from backend.modules.m3_reverse_engineer.multimodal_analyzer import multimodal_analyzer
from backend.modules.m4_director.content_planner import content_planner
from backend.modules.m5_post_production.capcut_clip_library import capcut_clip_library
from backend.modules.m5_post_production.production_pipeline import production_pipeline
from backend.modules.m6_delivery.package_builder import delivery_packager
from backend.modules.m7_continuous_memory.memory_loop import evolutionary_memory


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Lifecycle event: ensure DB tables, directories, and seed playbook exist on startup."""
    settings.ensure_directories()
    init_db()
    playbook_ingestor.ensure_seed_playbook()
    yield


app = FastAPI(
    title="TikTok Shop & App Growth Automation Engine",
    description="Local self-evolving platform for TikTok Shop Italy & Mobile App Organic Growth.",
    version="2.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# ---------------------------------------------------------------------------
# Diagnostics & System Health
# ---------------------------------------------------------------------------

@app.get("/health", status_code=status.HTTP_200_OK)
def health_check() -> Dict[str, Any]:
    """Diagnostic health check verifying SQLite, ChromaDB, and storage availability."""
    db_ok = False
    table_count = 0
    try:
        with get_db_connection() as conn:
            cursor = conn.execute("SELECT count(*) as cnt FROM sqlite_master WHERE type='table';")
            row = cursor.fetchone()
            table_count = row["cnt"] if row else 0
            db_ok = True
    except Exception:
        pass

    chroma_stats = {}
    chroma_ok = False
    try:
        chroma_stats = vector_store.get_stats()
        chroma_ok = True
    except Exception:
        pass

    return {
        "status": "healthy" if (db_ok and chroma_ok) else "degraded",
        "database": {
            "status": "connected" if db_ok else "error",
            "tables_found": table_count,
            "path": str(settings.DB_PATH),
        },
        "vector_store": {
            "status": "ready" if chroma_ok else "error",
            "stats": chroma_stats,
            "path": str(settings.CHROMA_PATH),
        },
        "dynamic_models": {
            "text_fast": settings.MODEL_TEXT_FAST,
            "multimodal": settings.MODEL_MULTIMODAL,
            "reasoning_pro": settings.MODEL_REASONING_PRO,
            "image_gen": settings.MODEL_IMAGE_GEN,
            "image_pro": settings.MODEL_IMAGE_PRO,
            "video_gen": settings.MODEL_VIDEO_GEN,
            "video_omni": settings.MODEL_VIDEO_OMNI,
            "video_provider": settings.VIDEO_PROVIDER,
            "has_api_key": bool(settings.GEMINI_API_KEY),
        },
        "financial_targets": {
            "monthly_goal_eur": settings.MONTHLY_INCOME_GOAL_EUR,
            "min_cr": settings.MIN_CONVERSION_RATE,
            "max_cr": settings.MAX_CONVERSION_RATE,
            "min_ai_feasibility": settings.MIN_AI_FEASIBILITY_SCORE,
        },
    }


@app.get("/api/config", status_code=status.HTTP_200_OK)
def get_public_config() -> Dict[str, Any]:
    """Expose non-sensitive operational config to frontend."""
    return {
        "models": {
            "fast": settings.MODEL_TEXT_FAST,
            "multimodal": settings.MODEL_MULTIMODAL,
            "reasoning_pro": settings.MODEL_REASONING_PRO,
            "image": settings.MODEL_IMAGE_GEN,
            "embedding": settings.MODEL_EMBEDDING,
        },
        "has_api_key": bool(settings.GEMINI_API_KEY),
        "income_goal": settings.MONTHLY_INCOME_GOAL_EUR,
        "qa_threshold": settings.QA_SCORE_THRESHOLD,
    }


@app.get("/api/models/discover")
def discover_models_endpoint() -> Dict[str, Any]:
    """Query Google AI Studio live to list all Text, Nano Banana, and Veo/Omni models unlocked on the key."""
    return discover_account_models()


# ---------------------------------------------------------------------------
# Safe Media Streaming & Zero-Cost Drop-Zone Pool
# ---------------------------------------------------------------------------

ALLOWED_DROP_BUCKETS = {"hooks", "app_clips", "product_photos"}


@app.get("/api/media")
def stream_local_media(path: str = Query(..., description="Absolute path inside project storage or Downloads")):
    """Safely stream generated MP4 videos and JPG slides to the React Dashboard."""
    requested = Path(path).resolve()
    allowed_roots = [
        settings.STORAGE_DIR.resolve(),
        Path("/Users/davide/Downloads").resolve(),
        settings.CAPCUT_GLOWY_DIR.resolve(),
    ]
    if not any(str(requested).startswith(str(root)) for root in allowed_roots):
        raise HTTPException(status_code=403, detail="Accesso al percorso negato")
    if not requested.exists() or not requested.is_file():
        raise HTTPException(status_code=404, detail="File media non trovato")

    ext_mime = {
        ".mp4": "video/mp4",
        ".mov": "video/quicktime",
        ".jpg": "image/jpeg",
        ".jpeg": "image/jpeg",
        ".png": "image/png",
        ".webp": "image/webp",
        ".m4a": "audio/mp4",
        ".mp3": "audio/mpeg",
    }
    return FileResponse(
        path=str(requested),
        media_type=ext_mime.get(requested.suffix.lower(), "application/octet-stream"),
    )


@app.get("/api/media-pool")
def get_media_pool_endpoint() -> Dict[str, Any]:
    """List all mined local GlowRay clips, Downloads aesthetic hooks, and Drop-Zone uploads (0€)."""
    return capcut_clip_library.list_available_media_pool()


@app.post("/api/drop-zone/upload")
async def upload_to_drop_zone(
    bucket: str = Query("hooks", description="hooks | app_clips | product_photos"),
    file: UploadFile = File(...),
):
    """Upload a video or image (e.g. from Gemini Pro web, Flow, Pinterest, or iPhone) into Drop-Zone."""
    if bucket not in ALLOWED_DROP_BUCKETS:
        raise HTTPException(status_code=400, detail=f"Bucket non valido. Usa: {sorted(ALLOWED_DROP_BUCKETS)}")
    safe_name = Path(file.filename or f"media_{uuid.uuid4().hex[:6]}.mp4").name
    dest_dir = settings.DROP_ZONE_DIR / bucket
    dest_dir.mkdir(parents=True, exist_ok=True)
    dest_path = dest_dir / safe_name
    with open(dest_path, "wb") as out_fp:
        shutil.copyfileobj(file.file, out_fp)
    return {
        "uploaded": True,
        "bucket": bucket,
        "filename": safe_name,
        "path": str(dest_path),
        "size_kb": round(dest_path.stat().st_size / 1024, 1),
    }


@app.delete("/api/drop-zone/{bucket}/{filename}")
def delete_from_drop_zone(bucket: str, filename: str):
    """Remove a user-uploaded file from the Drop-Zone."""
    if bucket not in ALLOWED_DROP_BUCKETS:
        raise HTTPException(status_code=400, detail="Bucket non valido")
    target = (settings.DROP_ZONE_DIR / bucket / Path(filename).name).resolve()
    if not target.exists():
        raise HTTPException(status_code=404, detail="File non trovato")
    target.unlink()
    return {"deleted": True, "filename": target.name}


# ---------------------------------------------------------------------------
# Module 1: Knowledge Base & Playbook RAG Endpoints
# ---------------------------------------------------------------------------

class RedditScrapeRequest(BaseModel):
    subreddits: Optional[List[str]] = None
    limit_per_sub: int = 8


@app.post("/api/playbook/seed")
def seed_playbook():
    """Ensure curated Italian TikTok Shop & App Promo playbook rules are loaded."""
    count = playbook_ingestor.ensure_seed_playbook()
    return {"seeded_rules": count, "vector_stats": vector_store.get_stats()}


@app.post("/api/playbook/ingest-docs")
def ingest_knowledge_base_docs():
    """Ingest local PDF, MD, and TXT guides from /knowledge_base into ChromaDB."""
    chunks = playbook_ingestor.ingest_local_documents()
    return {"ingested_chunks": chunks, "vector_stats": vector_store.get_stats()}


@app.post("/api/playbook/scrape-reddit")
def scrape_reddit_playbook(payload: RedditScrapeRequest):
    """Fetch top strategy posts from public Reddit .json endpoints into ChromaDB."""
    saved = playbook_ingestor.scrape_reddit_subreddits(
        subreddits=payload.subreddits,
        limit_per_sub=payload.limit_per_sub,
    )
    return {"saved_rules": saved, "vector_stats": vector_store.get_stats()}


# ---------------------------------------------------------------------------
# Module 2: Product Hunter, App Project Ingestor & Devil's Advocate
# ---------------------------------------------------------------------------

class ManualEvaluateRequest(BaseModel):
    product_name: str
    price_eur: float
    commission_pct: float
    category: str = "GENERAL"
    shop_url: Optional[str] = None
    image_paths: Optional[List[str]] = None


class LinkEvaluateRequest(BaseModel):
    url: str
    commission_pct: Optional[float] = 15.0


class AutoHuntRequest(BaseModel):
    query: str = "tiktok shop italia"
    max_items: int = 5


class LocalAppIngestRequest(BaseModel):
    project_path: str
    estimated_ltv_eur: float = 4.99
    app_store_url: Optional[str] = None


@app.post("/api/products/manual-evaluate", response_model=schemas.Product)
def evaluate_manual_product(payload: ManualEvaluateRequest):
    """Directly evaluate a physical product with explicit name, price, and commission."""
    return direct_parser.parse_and_evaluate_manual(
        product_name=payload.product_name,
        price_eur=payload.price_eur,
        commission_pct=payload.commission_pct,
        category=payload.category,
        shop_url=payload.shop_url,
        image_paths=payload.image_paths,
    )


@app.post("/api/products/link-evaluate", response_model=schemas.Product)
async def evaluate_product_link(payload: LinkEvaluateRequest):
    """Extract product metadata from TikTok Shop link and evaluate."""
    return await direct_parser.parse_tiktok_shop_url(
        url=payload.url,
        user_commission_pct=payload.commission_pct,
    )


@app.post("/api/products/screenshot-evaluate", response_model=schemas.Product)
async def evaluate_product_screenshot(file: UploadFile = File(...)):
    """Upload TikTok Affiliate mobile screenshot, OCR extract, and evaluate."""
    temp_path = settings.PRODUCTS_DIR / f"temp_{uuid.uuid4().hex[:8]}_{file.filename}"
    try:
        with open(temp_path, "wb") as buffer:
            shutil.copyfileobj(file.file, buffer)
        return direct_parser.parse_affiliate_screenshot(temp_path)
    finally:
        temp_path.unlink(missing_ok=True)


@app.post("/api/products/auto-hunt", response_model=List[schemas.Product])
async def trigger_auto_hunt(payload: AutoHuntRequest):
    """Run automated Playwright proxy-metric opportunity hunter on TikTok Italia."""
    return await auto_hunter.run_hunt(
        search_query=payload.query,
        max_items=payload.max_items,
    )


@app.post("/api/apps/ingest-local", response_model=schemas.Product)
def ingest_local_app_project(payload: LocalAppIngestRequest):
    """Ingest a local mobile app repository (e.g. SunTanApp / GlowRay) for TikTok App Promo."""
    try:
        return app_project_ingestor.ingest_local_project(
            project_dir=Path(payload.project_path),
            estimated_ltv_eur=payload.estimated_ltv_eur,
            custom_app_store_url=payload.app_store_url,
        )
    except FileNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e))


@app.get("/api/products", response_model=List[schemas.Product])
def get_products(
    status_filter: Optional[str] = Query(None, alias="status"),
    limit: int = Query(50, ge=1, le=100),
):
    """Retrieve all evaluated products and apps, optionally filtered by status."""
    return list_products(status=status_filter, limit=limit)


@app.get("/api/products/{product_id}", response_model=schemas.Product)
def get_single_product(product_id: str):
    """Get complete evaluation record for a single product or app."""
    prod = get_product(product_id)
    if not prod:
        raise HTTPException(status_code=404, detail="Prodotto non trovato")
    return prod


# ---------------------------------------------------------------------------
# Module 3: Reverse-Engineering Competitor & Creator Profile Audit
# ---------------------------------------------------------------------------

class CompetitorAnalyzeRequest(BaseModel):
    product_id: str
    url_or_path: str
    caption_hint: str = ""


class ProfileAuditRequest(BaseModel):
    profile_handle: str
    product_id: str
    max_posts: int = 4


class LocalLibraryAnalyzeRequest(BaseModel):
    product_id: str
    video_paths: Optional[List[str]] = None
    max_videos: int = 2


@app.post("/api/competitors/analyze-local-library", response_model=List[schemas.CompetitorAnalysisResult])
def analyze_local_video_library_endpoint(payload: LocalLibraryAnalyzeRequest):
    """Run live Gemini Multimodal analysis on local CapCut top videos (e.g. 16 TOP.mp4, 112.mp4)."""
    paths = payload.video_paths
    if not paths:
        candidates = [
            settings.CAPCUT_GLOWY_DIR / "16 TOP.mp4",
            settings.CAPCUT_GLOWY_DIR / "112.mp4",
        ]
        paths = [str(p) for p in candidates if p.exists()]
        if not paths and settings.CAPCUT_GLOWY_DIR.exists():
            paths = [str(p) for p in sorted(settings.CAPCUT_GLOWY_DIR.glob("*.mp4"))[: payload.max_videos]]
    if not paths:
        raise HTTPException(status_code=404, detail="Nessun video locale trovato da analizzare")
    return multimodal_analyzer.analyze_local_video_library(
        video_paths=paths[: payload.max_videos],
        product_id=payload.product_id,
    )


@app.post("/api/competitors/analyze", response_model=schemas.CompetitorAnalysisResult)
async def analyze_competitor_post(payload: CompetitorAnalyzeRequest):
    """Download a competitor video or Photo Mode carousel and extract full multimodal breakdown."""
    try:
        return await multimodal_analyzer.download_and_analyze(
            url_or_path=payload.url_or_path,
            product_id=payload.product_id,
            custom_caption_hint=payload.caption_hint,
        )
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))


@app.get("/api/competitors/{product_id}")
def list_competitor_analyses_for_product(product_id: str):
    """Return all saved reverse-engineering analyses for a product."""
    return get_competitor_analyses(product_id)


@app.post("/api/profiles/audit", response_model=schemas.ProfileAuditSummary)
async def audit_tiktok_creator_profile(payload: ProfileAuditRequest):
    """Scrape and audit recent videos/carousels on a TikTok profile (@username)."""
    posts = await dual_downloader.scrape_profile_posts(
        profile_handle=payload.profile_handle,
        max_posts=payload.max_posts,
    )
    analyses: List[schemas.CompetitorAnalysisResult] = []
    views_list: List[int] = []
    for p in posts:
        try:
            res = await multimodal_analyzer.download_and_analyze(
                url_or_path=p["url"],
                product_id=payload.product_id,
            )
            analyses.append(res)
            views_list.append(int(p.get("views_count", 0)))
        except Exception:
            continue
    return multimodal_analyzer.summarize_creator_profile(
        profile_handle=payload.profile_handle,
        analyses=analyses,
        views_per_post=views_list,
    )


# ---------------------------------------------------------------------------
# Module 4, 5 & 6: Autonomous Director, Rendering & Delivery
# ---------------------------------------------------------------------------

class PlanCampaignRequest(BaseModel):
    product_id: str
    preferred_format: Optional[schemas.CampaignFormat] = None
    preferred_archetype: Optional[schemas.CreativeArchetype] = None
    custom_angle_hint: Optional[str] = None


class RenderCampaignRequest(BaseModel):
    auto_send_telegram: bool = False


class OneClickGenerateRequest(BaseModel):
    product_id: str
    preferred_format: Optional[schemas.CampaignFormat] = None
    preferred_archetype: Optional[schemas.CreativeArchetype] = None
    custom_angle_hint: Optional[str] = None
    auto_send_telegram: bool = False


class BatchGenerateRequest(BaseModel):
    product_id: str
    count: int = 3
    preferred_format: Optional[schemas.CampaignFormat] = schemas.CampaignFormat.SHORT_VIDEO
    audio_mode_override: Optional[schemas.AudioMode] = None
    auto_send_telegram: bool = False


@app.post("/api/campaigns/batch-generate")
async def batch_generate_endpoint(payload: BatchGenerateRequest):
    """Zero-cost Combinatorial Factory: generate N unique anti-duplicate videos/carousels in 1 click."""
    try:
        return await production_pipeline.generate_combinatorial_batch(
            product_id=payload.product_id,
            count=payload.count,
            preferred_format=payload.preferred_format,
            audio_mode_override=payload.audio_mode_override,
            auto_send_telegram=payload.auto_send_telegram,
        )
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))


@app.post("/api/campaigns/plan")
def plan_campaign_endpoint(payload: PlanCampaignRequest):
    """Autonomously plan a Carousel or Multi-Scene Video blueprint with dynamic archetype rotation."""
    try:
        return content_planner.create_campaign_plan(
            product_id=payload.product_id,
            preferred_format=payload.preferred_format,
            preferred_archetype=payload.preferred_archetype,
            custom_angle_hint=payload.custom_angle_hint,
        )
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))


@app.post("/api/campaigns/{campaign_id}/render")
async def render_campaign_endpoint(
    campaign_id: str,
    payload: Optional[RenderCampaignRequest] = None,
):
    """Execute Vision QA composition, 1080x1920 Carousel/Video post-production, and packaging."""
    send_tg = payload.auto_send_telegram if payload else False
    try:
        return await production_pipeline.render_campaign(
            campaign_id=campaign_id,
            auto_send_telegram=send_tg,
        )
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))


@app.post("/api/campaigns/one-click-generate")
async def one_click_generate_endpoint(payload: OneClickGenerateRequest):
    """Plan + Vision QA + Render + Package in a single autonomous call."""
    planned = content_planner.create_campaign_plan(
        product_id=payload.product_id,
        preferred_format=payload.preferred_format,
        preferred_archetype=payload.preferred_archetype,
        custom_angle_hint=payload.custom_angle_hint,
    )
    rendered = await production_pipeline.render_campaign(
        campaign_id=planned["campaign_id"],
        auto_send_telegram=payload.auto_send_telegram,
    )
    return {
        "plan": planned,
        "production": rendered,
    }


@app.get("/api/campaigns")
def list_campaigns_endpoint(
    product_id: Optional[str] = None,
    status_filter: Optional[str] = Query(None, alias="status"),
    limit: int = 50,
):
    """List planned and rendered campaigns."""
    return list_campaigns(product_id=product_id, status=status_filter, limit=limit)


@app.get("/api/campaigns/{campaign_id}")
def get_campaign_detail_endpoint(campaign_id: str):
    """Retrieve campaign blueprint, generated assets, and performance logs."""
    camp = get_campaign(campaign_id)
    if not camp:
        raise HTTPException(status_code=404, detail="Campagna non trovata")
    assets = get_campaign_assets(campaign_id)
    perf = get_performance_history(campaign_id)
    return {
        "campaign": camp,
        "assets": assets,
        "performance_history": perf,
    }


@app.get("/api/campaigns/{campaign_id}/download-zip")
def download_campaign_zip(campaign_id: str):
    """Download ready-to-publish ZIP archive containing 1080x1920 slides/MP4 and checklist."""
    pkg_dir = settings.FINAL_PACKAGES_DIR / campaign_id
    zip_file = pkg_dir / f"tiktok_package_{campaign_id[:8]}.zip"
    if not zip_file.exists():
        raise HTTPException(status_code=404, detail="Pacchetto ZIP non ancora generato per questa campagna")
    return FileResponse(
        path=str(zip_file),
        media_type="application/zip",
        filename=zip_file.name,
    )


@app.post("/api/campaigns/{campaign_id}/deliver-telegram")
def deliver_existing_package_to_telegram(campaign_id: str):
    """Dispatch an already rendered campaign package to Telegram Bot."""
    manifest_file = settings.FINAL_PACKAGES_DIR / campaign_id / "manifest.json"
    if not manifest_file.exists():
        raise HTTPException(status_code=404, detail="Manifest pacchetto non trovato")
    pkg = schemas.DeliveryPackage.model_validate_json(manifest_file.read_text(encoding="utf-8"))
    sent = delivery_packager.send_to_telegram(pkg)
    return {"telegram_delivered": sent, "campaign_id": campaign_id}


# ---------------------------------------------------------------------------
# Module 7: Continuous Memory & Post-Mortem Evolution
# ---------------------------------------------------------------------------

@app.post("/api/memory/log-performance", response_model=schemas.PostMortemReport)
def log_performance_and_evolve(payload: schemas.PerformanceSnapshot):
    """Log 24H/72H/7D metrics, run causal post-mortem, and evolve SQLite + ChromaDB weights."""
    try:
        return evolutionary_memory.record_snapshot_and_evolve(payload)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))


@app.get("/api/memory/rules")
def get_learned_rules_endpoint(niche: Optional[str] = None, limit: int = 20):
    """Inspect top learned rules sorted by evolutionary confidence weight."""
    return get_top_learned_rules(niche=niche, limit=limit)


@app.get("/api/memory/analytics")
def get_memory_analytics_endpoint():
    """Return real ROI leaderboard by CreativeArchetype + total views, saves, conversions & rules."""
    return evolutionary_memory.get_dashboard_analytics()


if __name__ == "__main__":
    import uvicorn
    uvicorn.run("backend.main:app", host=settings.HOST, port=settings.PORT, reload=settings.DEBUG)
