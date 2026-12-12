"""Pydantic schemas and typed data contracts for all agentic modules.

Guarantees type-safety and structured communication between modules.
Supports Dual-Mode execution:
1. TIKTOK_SHOP: Affiliate physical products (Orange Cart, Product Mismatch QA).
2. APP_PROMO: Digital mobile apps (e.g. GlowRay / SunTanApp on App Store, UI screen showcase).
"""

from datetime import datetime
from enum import Enum
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field


# ---------------------------------------------------------------------------
# Enums
# ---------------------------------------------------------------------------

class CampaignMode(str, Enum):
    TIKTOK_SHOP = "TIKTOK_SHOP"
    APP_PROMO = "APP_PROMO"


class SourceType(str, Enum):
    DIRECT_LINK = "DIRECT_LINK"
    SCREENSHOT = "SCREENSHOT"
    AUTO_HUNT = "AUTO_HUNT"
    LOCAL_APP_PROJECT = "LOCAL_APP_PROJECT"


class FeasibilityCategory(str, Enum):
    WEARABLE_SIMPLE = "WEARABLE_SIMPLE"          # Felpe, t-shirt, gym sets, calze
    HOME_AESTHETIC = "HOME_AESTHETIC"            # Coperte, cuscini, tazze, scatole regalo
    ACCESSORIES_SIMPLE = "ACCESSORIES_SIMPLE"    # Cappelli, borse morbide, sciarpe
    DIGITAL_APP = "DIGITAL_APP"                  # App iOS/Android con UI screen nativo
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
    POV_REVEAL = "POV_REVEAL"
    TUTORIAL_STEP_BY_STEP = "TUTORIAL_STEP_BY_STEP"


class CampaignFormat(str, Enum):
    PHOTO_CAROUSEL = "PHOTO_CAROUSEL"
    SHORT_VIDEO = "SHORT_VIDEO"


class CreativeArchetype(str, Enum):
    UGC_SELFIE_HANDHELD_APP = "UGC_SELFIE_HANDHELD_APP"          # Ragazza/creator col cell in mano che tocca l'app vera
    POV_RELATABLE_PROBLEM_TO_DEMO = "POV_RELATABLE_PROBLEM_TO_DEMO"  # POV estetico -> taglio su utilizzo reale app
    SOCIAL_COMPETITION_FOMO = "SOCIAL_COMPETITION_FOMO"          # Sfida amici / classifica / mappa social
    MIRROR_TRYON_HONEST_FIT = "MIRROR_TRYON_HONEST_FIT"          # Selfie specchio iPhone indossando il capo vero
    WEEKLY_ROTATION_SERIES = "WEEKLY_ROTATION_SERIES"            # Serie multi-giorno / rotazione outfit
    CLOSEUP_TEXTURE_AND_PROOF = "CLOSEUP_TEXTURE_AND_PROOF"      # Dettaglio macro tessuto/qualità -> figura intera
    MYTH_BUSTING_STORYTIME = "MYTH_BUSTING_STORYTIME"            # Smonta un mito comune del target in tono diretto
    AESTHETIC_SILENT_TREND = "AESTHETIC_SILENT_TREND"            # Visual puro + scritta stroke CapCut + musica trend


class AudioMode(str, Enum):
    SILENT_TRENDING_BEAT = "SILENT_TRENDING_BEAT"                # Come 112.mp4 / 16 TOP.mp4: musica trend + testo stroke
    SPOKEN_ITALIAN_VOICEOVER = "SPOKEN_ITALIAN_VOICEOVER"        # Voce parlata naturale italiana
    NATIVE_VIDEO_AUDIO = "NATIVE_VIDEO_AUDIO"                    # Audio nativo generato da Veo 3.1 / Omni


class ProductTruthSheet(BaseModel):
    product_id: str
    campaign_mode: CampaignMode
    canonical_name: str
    visual_invariants: List[str] = Field(default_factory=list, description="Dettagli visivi da preservare 1:1")
    forbidden_hallucinations: List[str] = Field(default_factory=list, description="Errori IA vietati")
    target_persona: str
    emotional_triggers: List[str] = Field(default_factory=list)
    reference_image_paths: List[str] = Field(default_factory=list)
    real_video_clip_paths: List[str] = Field(default_factory=list)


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
    APP_UI_MOCKUP = "APP_UI_MOCKUP"
    AI_BASE_IMAGE = "AI_BASE_IMAGE"
    COMPOSITED_SLIDE = "COMPOSITED_SLIDE"
    AUDIO_VOICE = "AUDIO_VOICE"
    SUBTITLE_TRACK = "SUBTITLE_TRACK"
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
    APP_DEMO_FLOW = "APP_DEMO_FLOW"


class FormatApplicability(str, Enum):
    PHOTO_CAROUSEL = "PHOTO_CAROUSEL"
    SHORT_VIDEO = "SHORT_VIDEO"
    BOTH = "BOTH"


# ---------------------------------------------------------------------------
# Module 2: Product Hunter, App Project Ingestor & Devil's Advocate
# ---------------------------------------------------------------------------

class ProductBase(BaseModel):
    product_name: str
    category: str
    shop_url: Optional[str] = None
    price_eur: float = Field(..., ge=0.0, description="Prezzo vendita o LTV in euro")
    commission_pct: float = Field(..., gt=0, le=100, description="Percentuale commissione o margine netto")


class AppProjectMetadata(BaseModel):
    app_name: str
    slug: str
    bundle_id: Optional[str] = None
    tagline: str
    core_features: List[str] = Field(default_factory=list)
    pain_points_solved: List[str] = Field(default_factory=list)
    brand_colors: List[str] = Field(default_factory=list)
    icon_path: Optional[str] = None
    visual_asset_paths: List[str] = Field(default_factory=list)
    target_demographic: str = "ragazze e ragazzi 18-34 anni amanti di sole, mare, skincare ed estetica estiva"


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
# Module 3: Competitor & Creator Profile Reverse Engineering
# ---------------------------------------------------------------------------

class SlideAnalysis(BaseModel):
    slide_index: int
    text_overlay: Optional[str] = None
    visual_description: str
    purpose: str = Field(..., description="Es. Hook, Proof, App Demo, Sizing, CTA")


class CompetitorAnalysisResult(BaseModel):
    source_url: str
    media_type: MediaType
    slide_or_scene_count: int
    hook_type: HookType
    hook_text: Optional[str] = None
    visual_setting: str = Field(..., description="Es. Specchio camera da letto, spiaggia luce solare, spogliatoio")
    estimated_creator_demographic: str
    conversion_triggers: List[str] = Field(default_factory=list)
    slides_breakdown: List[SlideAnalysis] = Field(default_factory=list)
    full_gemini_analysis_json: Dict[str, Any] = Field(default_factory=dict)


class ProfileAuditSummary(BaseModel):
    profile_handle: str
    posts_analyzed: int
    avg_views: float
    best_performing_format: MediaType
    winning_hooks: List[str] = Field(default_factory=list)
    weaknesses_detected: List[str] = Field(default_factory=list)
    next_content_recommendations: List[str] = Field(default_factory=list)
    post_analyses: List[CompetitorAnalysisResult] = Field(default_factory=list)


# ---------------------------------------------------------------------------
# Module 4: Autonomous Director & Visual QA
# ---------------------------------------------------------------------------

class PlannedSlide(BaseModel):
    slide_number: int
    angle: str = Field(..., description="Es. Selfie specchio figura intera, iPhone in mano con app visibile")
    visual_type: str = Field(
        default="UGC_SCENE",
        description="UGC_SCENE | PRODUCT_TRYON | HANDHELD_APP_PHONE | REAL_APP_CLIP"
    )
    text_headline: str
    text_subheadline: Optional[str] = None
    voiceover_script: Optional[str] = Field(
        default=None,
        description="Battuta parlata naturale in italiano (se audio_mode usa voce)"
    )
    duration_sec: float = Field(default=4.0, ge=1.5, le=12.0)
    text_style: str = Field(
        default="TIKTOK_CLASSIC_STROKE",
        description="TIKTOK_CLASSIC_STROKE | TIKTOK_PILL_WHITE | TIKTOK_PILL_YELLOW"
    )
    ugc_prompt: str = Field(..., description="Prompt fotografico iPhone 15 raw realistico per Nano Banana / Veo")
    motion_prompt: Optional[str] = Field(
        default=None,
        description="Prompt di movimento naturale per Veo 3.1 / Higgsfield Image-to-Video"
    )
    reference_image_path: Optional[str] = Field(
        default=None,
        description="Foto reale prodotto o screenshot reale GlowRay passato come reference 1:1"
    )
    real_video_clip_path: Optional[str] = Field(
        default=None,
        description="Percorso clip .mp4 reale (opzionale per tagli ibridi)"
    )
    clip_start_sec: float = Field(default=0.0, ge=0.0)
    product_placement: str = Field(..., description="Come il prodotto o l'app UI è mostrato nella scena")
    app_ui_screen_note: Optional[str] = None


class CampaignBlueprint(BaseModel):
    campaign_mode: CampaignMode = CampaignMode.TIKTOK_SHOP
    creative_archetype: CreativeArchetype = CreativeArchetype.MIRROR_TRYON_HONEST_FIT
    audio_mode: AudioMode = AudioMode.SILENT_TRENDING_BEAT
    product_id: str
    recommended_format: CampaignFormat
    format_rationale: str
    title_hook: str
    target_audience: str
    voice_gender: str = Field(default="FEMALE", description="FEMALE (Elsa) | MALE (Diego)")
    slides: List[PlannedSlide] = Field(default_factory=list)
    suggested_trending_audio: Optional[str] = None
    seo_caption: Optional[str] = None
    hashtags: List[str] = Field(default_factory=list)


class VisionQAResult(BaseModel):
    passed: bool
    total_score: float = Field(..., ge=0.0, le=10.0)
    product_fidelity_score: float = Field(..., ge=0.0, le=10.0)
    anatomy_realism_score: float = Field(..., ge=0.0, le=10.0)
    ugc_authenticity_score: float = Field(..., ge=0.0, le=10.0)
    safe_zone_compliance_score: float = Field(default=10.0, ge=0.0, le=10.0)
    detected_flaws: List[str] = Field(default_factory=list)
    corrective_prompt_patch: Optional[str] = None


# ---------------------------------------------------------------------------
# Module 5 & 6: Policy Guard & Delivery Package
# ---------------------------------------------------------------------------

class PolicyCheckResult(BaseModel):
    passed: bool
    campaign_mode: CampaignMode
    violations: List[str] = Field(default_factory=list)
    warnings: List[str] = Field(default_factory=list)
    sanitized_texts: List[str] = Field(default_factory=list)


class DeliveryPackage(BaseModel):
    campaign_id: str
    product_id: str
    campaign_mode: CampaignMode = CampaignMode.TIKTOK_SHOP
    format: CampaignFormat
    media_file_paths: List[str]
    audio_file_path: Optional[str] = None
    subtitle_file_path: Optional[str] = None
    seo_title: str
    caption_text: str
    hashtags: List[str]
    suggested_audio_title: str
    publishing_checklist: List[str] = Field(default_factory=list)
    affiliate_linking_checklist: List[str] = Field(default_factory=list)
    telegram_delivered: bool = False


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
