"""FastAPI Application Entrypoint for TikTok Shop Affiliate Automation Engine.

Exposes REST APIs for modules M1 through M7 and serves system diagnostics.
"""

from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any, Dict, List, Optional
import shutil
import uuid
from fastapi import FastAPI, File, Form, HTTPException, Query, UploadFile, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from backend.config import settings
from backend.core.database import init_db, get_db_connection, list_products, get_product
from backend.core.vector_store import vector_store
from backend.core import schemas
from backend.modules.m2_product_hunter.direct_input import direct_parser
from backend.modules.m2_product_hunter.auto_hunter import auto_hunter
from backend.modules.m2_product_hunter.devils_advocate import devils_advocate


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Lifecycle event: ensure DB tables and directories exist on startup."""
    settings.ensure_directories()
    init_db()
    yield


app = FastAPI(
    title="TikTok Shop Affiliate Automation Engine",
    description="Local self-evolving platform for TikTok Shop Italy automation with dynamic Google AI Studio models.",
    version="1.0.0",
    lifespan=lifespan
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
    except Exception as e:
        pass

    chroma_stats = {}
    chroma_ok = False
    try:
        chroma_stats = vector_store.get_stats()
        chroma_ok = True
    except Exception as e:
        pass

    return {
        "status": "healthy" if (db_ok and chroma_ok) else "degraded",
        "database": {
            "status": "connected" if db_ok else "error",
            "tables_found": table_count,
            "path": str(settings.DB_PATH)
        },
        "vector_store": {
            "status": "ready" if chroma_ok else "error",
            "stats": chroma_stats,
            "path": str(settings.CHROMA_PATH)
        },
        "dynamic_models": {
            "text_fast": settings.MODEL_TEXT_FAST,
            "multimodal": settings.MODEL_MULTIMODAL,
            "image_gen": settings.MODEL_IMAGE_GEN,
            "embedding": settings.MODEL_EMBEDDING,
            "has_api_key": bool(settings.GEMINI_API_KEY)
        },
        "financial_targets": {
            "monthly_goal_eur": settings.MONTHLY_INCOME_GOAL_EUR,
            "min_cr": settings.MIN_CONVERSION_RATE,
            "max_cr": settings.MAX_CONVERSION_RATE,
            "min_ai_feasibility": settings.MIN_AI_FEASIBILITY_SCORE
        }
    }


@app.get("/api/config", status_code=status.HTTP_200_OK)
def get_public_config() -> Dict[str, Any]:
    """Expose non-sensitive operational config to frontend."""
    return {
        "models": {
            "fast": settings.MODEL_TEXT_FAST,
            "multimodal": settings.MODEL_MULTIMODAL,
            "image": settings.MODEL_IMAGE_GEN,
            "embedding": settings.MODEL_EMBEDDING
        },
        "has_api_key": bool(settings.GEMINI_API_KEY),
        "income_goal": settings.MONTHLY_INCOME_GOAL_EUR,
        "qa_threshold": settings.QA_SCORE_THRESHOLD
    }


# ---------------------------------------------------------------------------
# Module 2: Product Hunter & Devil's Advocate Endpoints
# ---------------------------------------------------------------------------

class ManualEvaluateRequest(BaseModel):
    product_name: str
    price_eur: float
    commission_pct: float
    category: str = "GENERAL"
    shop_url: Optional[str] = None


class LinkEvaluateRequest(BaseModel):
    url: str
    commission_pct: Optional[float] = 15.0


class AutoHuntRequest(BaseModel):
    query: str = "tiktok shop italia"
    max_items: int = 5


@app.post("/api/products/manual-evaluate", response_model=schemas.Product)
def evaluate_manual_product(payload: ManualEvaluateRequest):
    """Directly evaluate a product with explicit name, price, and commission."""
    return direct_parser.parse_and_evaluate_manual(
        product_name=payload.product_name,
        price_eur=payload.price_eur,
        commission_pct=payload.commission_pct,
        category=payload.category,
        shop_url=payload.shop_url
    )


@app.post("/api/products/link-evaluate", response_model=schemas.Product)
async def evaluate_product_link(payload: LinkEvaluateRequest):
    """Extract product metadata from TikTok Shop link and evaluate."""
    return await direct_parser.parse_tiktok_shop_url(
        url=payload.url,
        user_commission_pct=payload.commission_pct
    )


@app.post("/api/products/screenshot-evaluate", response_model=schemas.Product)
async def evaluate_product_screenshot(file: UploadFile = File(...)):
    """Upload TikTok Affiliate mobile screenshot, OCR extract, and evaluate."""
    temp_path = settings.PRODUCTS_DIR / f"temp_{uuid.uuid4().hex[:8]}_{file.filename}"
    try:
        with open(temp_path, "wb") as buffer:
            shutil.copyfileobj(file.file, buffer)
        product = direct_parser.parse_affiliate_screenshot(temp_path)
        return product
    finally:
        if temp_path.exists():
            try:
                temp_path.unlink()
            except Exception:
                pass


@app.post("/api/products/auto-hunt", response_model=List[schemas.Product])
async def trigger_auto_hunt(payload: AutoHuntRequest):
    """Run automated Playwright proxy-metric opportunity hunter on TikTok Italia."""
    results = await auto_hunter.run_hunt(
        search_query=payload.query,
        max_items=payload.max_items
    )
    return results


@app.get("/api/products", response_model=List[schemas.Product])
def get_products(
    status_filter: Optional[str] = Query(None, alias="status"),
    limit: int = Query(50, ge=1, le=100)
):
    """Retrieve all evaluated products, optionally filtered by status (APPROVED/REJECTED)."""
    return list_products(status=status_filter, limit=limit)


@app.get("/api/products/{product_id}", response_model=schemas.Product)
def get_single_product(product_id: str):
    """Get complete evaluation record and proxy metrics for a single product."""
    prod = get_product(product_id)
    if not prod:
        raise HTTPException(status_code=404, detail="Prodotto non trovato")
    return prod


if __name__ == "__main__":
    import uvicorn
    uvicorn.run("backend.main:app", host=settings.HOST, port=settings.PORT, reload=settings.DEBUG)
