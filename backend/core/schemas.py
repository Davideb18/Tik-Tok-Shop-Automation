"""Pydantic schemas and typed data contracts for all agentic modules.

Guarantees type-safety and structured communication between modules.
"""

from datetime import datetime
from enum import Enum
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field


# ---------------------------------------------------------------------------
# Enums
# ---------------------------------------------------------------------------

class SourceType(str, Enum):
    DIRECT_LINK = "DIRECT_LINK"
    SCREENSHOT = "SCREENSHOT"
    AUTO_HUNT = "AUTO_HUNT"


class FeasibilityCategory(str, Enum):
    WEARABLE_SIMPLE = "WEARABLE_SIMPLE"          # Felpe, t-shirt, gym sets, calze
    HOME_AESTHETIC = "HOME_AESTHETIC"            # Coperte, cuscini, tazze, scatole regalo
    ACCESSORIES_SIMPLE = "ACCESSORIES_SIMPLE"    # Cappelli, borse morbide, sciarpe
    COMPLEX_MECHANICAL = "COMPLEX_MECHANICAL"    # Elettronica, orologi meccanici, attrezzi
    FORBIDDEN_CATEGORY = "FORBIDDEN_CATEGORY"    # Integratori, cosmetica curativa, cibo


class ProductStatus(str, Enum):
    PENDING = "PENDING"
    APPROVED = "APPROVED"
    REJECTED = "REJECTED"


class MediaType(str, Enum):
    PHOTO_CAROUSEL = "PHOTO_CAROUSEL"
    VIDEO = "VIDEO"


class HookType(str, Enum):
    PROBLEM_STATEMENT = "PROBLEM_STATEMENT"
    AESTHETIC_SHOWCASE = "AESTHETIC_SHOWCASE"
    DAY_BY_DAY_OUTFIT = "DAY_BY_DAY_OUTFIT"
    CURIOSITY_GAP = "CURIOSITY_GAP"
    HONEST_REVIEW = "HONEST_REVIEW"
    PRICE_SHOCK = "PRICE_SHOCK"


class CampaignFormat(str, Enum):
    PHOTO_CAROUSEL = "PHOTO_CAROUSEL"
    SHORT_VIDEO = "SHORT_VIDEO"


class CampaignStatus(str, Enum):
    PLANNED = "PLANNED"
    ASSETS_GENERATED = "ASSETS_GENERATED"
    RENDERED = "RENDERED"
    DELIVERED = "DELIVERED"
    PUBLISHED = "PUBLISHED"
    FAILED = "FAILED"


class AssetType(str, Enum):
    PRODUCT_RAW = "PRODUCT_RAW"
    PRODUCT_MASKED = "PRODUCT_MASKED"
    AI_BASE_IMAGE = "AI_BASE_IMAGE"
    COMPOSITED_SLIDE = "COMPOSITED_SLIDE"
    AUDIO_VOICE = "AUDIO_VOICE"
    FINAL_VIDEO = "FINAL_VIDEO"


class CheckpointInterval(str, Enum):
    CHECK_24H = "24H"
    CHECK_72H = "72H"
    CHECK_7D = "7D"


class RuleCategory(str, Enum):
    HOOK = "HOOK"
    VISUAL_ANGLE = "VISUAL_ANGLE"
    SLIDE_PACING = "SLIDE_PACING"
    COLORWAY_SHOWCASE = "COLORWAY_SHOWCASE"
    CTA_TEXT = "CTA_TEXT"
    OFFER_FRAMING = "OFFER_FRAMING"


class FormatApplicability(str, Enum):
    PHOTO_CAROUSEL = "PHOTO_CAROUSEL"
    SHORT_VIDEO = "SHORT_VIDEO"
    BOTH = "BOTH"


# ---------------------------------------------------------------------------
# Module 2: Product Hunter & Devil's Advocate
# ---------------------------------------------------------------------------

class ProductBase(BaseModel):
    product_name: str
    category: str
    shop_url: Optional[str] = None
    price_eur: float = Field(..., gt=0, description="Prezzo di vendita in euro")
    commission_pct: float = Field(..., gt=0, le=100, description="Percentuale commissione affiliate")


class ProductEvaluationRequest(BaseModel):
    source_type: SourceType
    product_url: Optional[str] = None
    screenshot_path: Optional[str] = None
    raw_text: Optional[str] = None


class DevilsAdvocateVerdict(BaseModel):
    net_profit_per_sale: float = Field(..., description="Guadagno netto per vendita (EUR)")
    target_sales_for_goal: int = Field(..., description="Vendite mensili necessarie per raggiungere il target")
    est_views_needed: int = Field(..., description="Views minime stimate con conversion rate realistico")
    ai_feasibility_score: float = Field(..., ge=1.0, le=10.0, description="Punteggio realismo IA (1-10)")
    feasibility_category: FeasibilityCategory
    status: ProductStatus
    verdict_explanation: str = Field(..., description="Analisi cinica matematica e visiva")


class Product(ProductBase):
    id: str
    source_type: SourceType
    net_profit_per_sale: float
    target_sales_for_100eur: int
    est_views_needed: int
    ai_feasibility_score: float
    feasibility_category: FeasibilityCategory
    status: ProductStatus
    verdict_explanation: str
    product_image_paths: List[str] = Field(default_factory=list)
    raw_metadata_json: Optional[Dict[str, Any]] = None
    created_at: Optional[datetime] = None


# ---------------------------------------------------------------------------
# Module 3: Competitor Reverse Engineering
# ---------------------------------------------------------------------------

class SlideAnalysis(BaseModel):
    slide_index: int
    text_overlay: Optional[str] = None
    visual_description: str
    purpose: str = Field(..., description="Es. Hook, Proof, Sizing, CTA")


class CompetitorAnalysisResult(BaseModel):
    source_url: str
    media_type: MediaType
    slide_or_scene_count: int
    hook_type: HookType
    hook_text: Optional[str] = None
    visual_setting: str = Field(..., description="Es. Specchio camera da letto, armadietto palestra")
    estimated_creator_demographic: str
    conversion_triggers: List[str] = Field(default_factory=list)
    slides_breakdown: List[SlideAnalysis] = Field(default_factory=list)
    full_gemini_analysis_json: Dict[str, Any] = Field(default_factory=dict)


# ---------------------------------------------------------------------------
# Module 4: Autonomous Director & Visual QA
# ---------------------------------------------------------------------------

class PlannedSlide(BaseModel):
    slide_number: int
    angle: str = Field(..., description="Es. Selfie specchio figura intera, primo piano dettaglio tessuto")
    text_headline: str
    text_subheadline: Optional[str] = None
    ugc_prompt: str = Field(..., description="Prompt per generazione scena iPhone amatoriale")
    product_placement: str = Field(..., description="Come il prodotto è indossato o posizionato")


class CampaignBlueprint(BaseModel):
    product_id: str
    recommended_format: CampaignFormat
    format_rationale: str
    title_hook: str
    target_audience: str
    slides: List[PlannedSlide] = Field(default_factory=list)
    suggested_trending_audio: Optional[str] = None


class VisionQAResult(BaseModel):
    passed: bool
    total_score: float = Field(..., ge=0.0, le=10.0)
    product_fidelity_score: float = Field(..., ge=0.0, le=10.0)
    anatomy_realism_score: float = Field(..., ge=0.0, le=10.0)
    ugc_authenticity_score: float = Field(..., ge=0.0, le=10.0)
    detected_flaws: List[str] = Field(default_factory=list)
    corrective_prompt_patch: Optional[str] = None


# ---------------------------------------------------------------------------
# Module 5 & 6: Delivery Package
# ---------------------------------------------------------------------------

class DeliveryPackage(BaseModel):
    campaign_id: str
    product_id: str
    format: CampaignFormat
    media_file_paths: List[str]
    seo_title: str
    caption_text: str
    hashtags: List[str]
    suggested_audio_title: str
    affiliate_linking_checklist: List[str]


# ---------------------------------------------------------------------------
# Module 7: Continuous Memory & Post-Mortem
# ---------------------------------------------------------------------------

class PerformanceSnapshot(BaseModel):
    campaign_id: str
    checkpoint: CheckpointInterval
    views_count: int
    likes_count: int = 0
    comments_count: int = 0
    shares_count: int = 0
    saves_count: int = 0
    orders_count: int = 0
    commission_earned_eur: float = 0.0
    capture_source: str = "PUBLIC_SCRAPER"


class PostMortemReport(BaseModel):
    campaign_id: str
    performance_tier: str = Field(..., description="VIRAL, PROFITABLE, AVERAGE, FLOP")
    views: int
    primary_success_factor: Optional[str] = None
    primary_failure_factor: Optional[str] = None
    extracted_rule: str
    rule_category: RuleCategory
    confidence_delta: float = Field(..., description="+0.5 se successo, -0.5 se flop")

