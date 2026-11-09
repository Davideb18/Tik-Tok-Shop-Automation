"""Configuration module for TikTok Shop Automation Platform.

Dynamic model endpoints and local operational parameters.
Zero hardcoding: all models and thresholds loaded from environment.
"""

from pathlib import Path
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    # Google AI Studio Configuration
    GEMINI_API_KEY: str = ""
    
    # Dynamic Google AI Studio Models (Zero hardcoding in codebase)
    MODEL_TEXT_FAST: str = "gemini-3.5-flash-lite"
    MODEL_MULTIMODAL: str = "gemini-3.8-flash"
    MODEL_REASONING_PRO: str = "gemini-3.8-pro"
    MODEL_IMAGE_GEN: str = "imagen-3.0-generate-002"
    MODEL_EMBEDDING: str = "text-embedding-004"
    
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
    RAW_GENERATIONS_DIR: Path = STORAGE_DIR / "raw_generations"
    FINAL_PACKAGES_DIR: Path = STORAGE_DIR / "final_packages"
    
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
            self.RAW_GENERATIONS_DIR,
            self.FINAL_PACKAGES_DIR,
            self.KNOWLEDGE_BASE_DIR / "guides",
        ]
        for directory in directories:
            directory.mkdir(parents=True, exist_ok=True)


settings = Settings()
settings.ensure_directories()

