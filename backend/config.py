"""Configuration module for TikTok Shop & App Growth Automation Platform (2026 Stack).

Dynamic model endpoints and local operational parameters.
Zero hardcoding: all models, video providers, and thresholds loaded from .env.
"""

from pathlib import Path
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    # Google AI Studio Configuration
    GEMINI_API_KEY: str = ""

    # 2026 Google AI Studio Models (Verified via live model_discovery)
    MODEL_TEXT_FAST: str = "gemini-3.5-flash-lite"        # 500 RPD Free Tier
    MODEL_MULTIMODAL: str = "gemini-3.8-flash"            # 20 RPD Free Tier (Video/Vision QA)
    MODEL_REASONING_PRO: str = "gemini-4-hydrogen"        # 20 RPD Free Tier (Gemini 4 Reasoning)
    MODEL_TTS: str = "gemini-3.8-flash-tts"               # 10 RPD Free Tier (Native Neural TTS)

    # Nano Banana Image Family (Requires Paid Tier / Cloud Credits on AI Studio)
    MODEL_IMAGE_GEN: str = "gemini-nano-banana-2.1"       # Latest Nano Banana 2.1
    MODEL_IMAGE_PRO: str = "gemini-3-pro-image"           # Nano Banana Pro (sharp App UI & Try-On)

    # Video Generation & Native Audio Models (Requires Paid Tier / Cloud Credits)
    MODEL_VIDEO_GEN: str = "gemini-omni-1.2-flash"
    MODEL_VIDEO_OMNI: str = "gemini-omni-1.2-flash"
    MODEL_EMBEDDING: str = "gemini-embedding-2"           # 1,000 RPD Free Tier

    # Pluggable External Video Providers (Optional: Higgsfield / Fal Kling)
    VIDEO_PROVIDER: str = "auto"  # auto | google_veo | higgsfield | fal_kling | real_clips
    HIGGSFIELD_API_KEY: str = ""
    HIGGSFIELD_API_URL: str = "https://platform.higgsfield.ai/v1/generations"
    FAL_API_KEY: str = ""

    # Strict Quality Enforcement (Zero Fake Mockups in Production)
    ALLOW_SYNTHETIC_TEST_FALLBACK: bool = False

    # Financial & Conversion Parameters (Italy TikTok Shop)
    MONTHLY_INCOME_GOAL_EUR: float = 100.0
    MIN_CONVERSION_RATE: float = 0.0005  # 0.05%
    MAX_CONVERSION_RATE: float = 0.0020  # 0.20%
    MIN_AI_FEASIBILITY_SCORE: float = 6.0
    QA_SCORE_THRESHOLD: float = 8.5

    # Telegram Delivery
    TELEGRAM_BOT_TOKEN: str = ""
    TELEGRAM_CHAT_ID: str = ""

    # Server Settings
    HOST: str = "127.0.0.1"
    PORT: int = 8000
    DEBUG: bool = True

    # Filesystem Paths
    BASE_DIR: Path = Path(__file__).resolve().parent.parent
    DATA_DIR: Path = BASE_DIR / "backend" / "data"
    DB_PATH: Path = DATA_DIR / "db" / "experiments.db"
    CHROMA_PATH: Path = DATA_DIR / "chroma"
    TIKTOK_SESSION_DIR: Path = DATA_DIR / "tiktok_session"

    STORAGE_DIR: Path = BASE_DIR / "storage"
    DOWNLOADS_DIR: Path = STORAGE_DIR / "downloads"
    PRODUCTS_DIR: Path = STORAGE_DIR / "products"
    APP_CLIPS_DIR: Path = STORAGE_DIR / "app_clips"
    DROP_ZONE_DIR: Path = STORAGE_DIR / "drop_zone"
    RAW_GENERATIONS_DIR: Path = STORAGE_DIR / "raw_generations"
    FINAL_PACKAGES_DIR: Path = STORAGE_DIR / "final_packages"

    # External Local Video Library (e.g. User's CapCut Glowy exports)
    CAPCUT_GLOWY_DIR: Path = Path("/Users/davide/Desktop/VIDEO CAP CUT/Glowy")
    KNOWLEDGE_BASE_DIR: Path = BASE_DIR / "knowledge_base"

    model_config = SettingsConfigDict(
        env_file=Path(__file__).resolve().parent.parent / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    def ensure_directories(self) -> None:
        """Create all required persistent storage directories if missing."""
        directories = [
            self.DATA_DIR / "db",
            self.CHROMA_PATH,
            self.TIKTOK_SESSION_DIR,
            self.DOWNLOADS_DIR,
            self.PRODUCTS_DIR,
            self.APP_CLIPS_DIR / "glowray",
            self.DROP_ZONE_DIR / "hooks",
            self.DROP_ZONE_DIR / "app_clips",
            self.DROP_ZONE_DIR / "product_photos",
            self.RAW_GENERATIONS_DIR,
            self.FINAL_PACKAGES_DIR,
            self.KNOWLEDGE_BASE_DIR / "guides",
        ]
        for directory in directories:
            directory.mkdir(parents=True, exist_ok=True)


settings = Settings()
settings.ensure_directories()
