"""Module 5: Post-Production Engine (1080x1920 Carousels, TTS, H.264 Video, Policy Guard)."""

from backend.modules.m5_post_production.policy_guard import policy_guard
from backend.modules.m5_post_production.carousel_builder import carousel_builder
from backend.modules.m5_post_production.tts_engine import tts_engine
from backend.modules.m5_post_production.video_editor import video_editor

__all__ = ["policy_guard", "carousel_builder", "tts_engine", "video_editor"]
