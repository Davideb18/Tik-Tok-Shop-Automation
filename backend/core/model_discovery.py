"""Live Model Discovery & Capability Inspector for Google AI Studio.

Queries `client.models.list()` with the user's `GEMINI_API_KEY` and categorizes
all unlocked models on their account across:
- Reasoning & Multimodal Text
- Nano Banana Image Generation & Editing
- Veo / Omni Video Generation
- Embeddings
"""

from typing import Any, Dict, List
from google import genai

from backend.config import settings


def discover_account_models(api_key: str = "") -> Dict[str, Any]:
    """Query Google AI Studio for all models accessible by the active API key."""
    key = api_key or settings.GEMINI_API_KEY
    if not key:
        return {
            "authenticated": False,
            "message": "GEMINI_API_KEY vuota in .env. Inserisci la chiave per vedere i modelli attivi sul tuo account.",
            "text_and_multimodal": [],
            "image_nano_banana": [],
            "video_veo_and_omni": [],
            "embeddings": [],
        }

    client = genai.Client(api_key=key)
    text_models: List[str] = []
    image_models: List[str] = []
    video_models: List[str] = []
    embed_models: List[str] = []

    try:
        for m in client.models.list():
            name = (m.name or "").replace("models/", "")
            low = name.lower()
            if "embed" in low:
                embed_models.append(name)
            elif any(k in low for k in ["veo", "video", "omni"]):
                video_models.append(name)
            elif any(k in low for k in ["image", "imagen", "banana"]):
                image_models.append(name)
            elif "gemini" in low:
                text_models.append(name)
    except Exception as e:
        return {
            "authenticated": False,
            "message": f"Impossibile interrogare Google AI Studio ({type(e).__name__}): {e}",
            "text_and_multimodal": [],
            "image_nano_banana": [],
            "video_veo_and_omni": [],
            "embeddings": [],
        }

    return {
        "authenticated": True,
        "configured_defaults": {
            "text_fast": settings.MODEL_TEXT_FAST,
            "multimodal": settings.MODEL_MULTIMODAL,
            "reasoning_pro": settings.MODEL_REASONING_PRO,
            "image_gen": settings.MODEL_IMAGE_GEN,
            "image_pro": settings.MODEL_IMAGE_PRO,
            "video_gen": settings.MODEL_VIDEO_GEN,
            "video_omni": settings.MODEL_VIDEO_OMNI,
        },
        "text_and_multimodal": sorted(text_models),
        "image_nano_banana": sorted(image_models),
        "video_veo_and_omni": sorted(video_models),
        "embeddings": sorted(embed_models),
    }


if __name__ == "__main__":
    import json
    print(json.dumps(discover_account_models(), indent=2, ensure_ascii=False))
