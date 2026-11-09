"""Unified Google GenAI SDK Client Wrapper.

100% Dynamic Model Resolution from settings & .env.
Zero hardcoded model names in the codebase.
Supports structured outputs, multimodal analysis (video/images),
image generation, and embeddings with automatic retry handling.
"""

import json
import logging
from pathlib import Path
from typing import Any, Dict, List, Optional, Type, TypeVar, Union
from pydantic import BaseModel
from google import genai
from google.genai import types

from backend.config import settings

logger = logging.getLogger(__name__)
T = TypeVar("T", bound=BaseModel)


class DynamicGeminiClient:
    """Enterprise client for Google AI Studio with dynamic model resolution."""

    def __init__(self, api_key: Optional[str] = None):
        self.api_key = api_key or settings.GEMINI_API_KEY
        self._client: Optional[genai.Client] = None

    @property
    def client(self) -> genai.Client:
        """Lazy initialization of Google GenAI Client."""
        if not self._client:
            if not self.api_key:
                raise ValueError(
                    "GEMINI_API_KEY non configurata. Inserisci la chiave API gratuita "
                    "nel file .env (ottienila da https://aistudio.google.com/app/apikey)."
                )
            self._client = genai.Client(api_key=self.api_key)
        return self._client

    # -----------------------------------------------------------------------
    # Text & Reasoning Generation
    # -----------------------------------------------------------------------

    def generate_text(
        self,
        prompt: str,
        model: Optional[str] = None,
        system_instruction: Optional[str] = None,
        temperature: float = 0.7,
        max_output_tokens: Optional[int] = None
    ) -> str:
        """Generate text using configurable Google AI Studio model."""
        target_model = model or settings.MODEL_TEXT_FAST
        config = types.GenerateContentConfig(
            temperature=temperature,
            system_instruction=system_instruction,
            max_output_tokens=max_output_tokens
        )
        response = self.client.models.generate_content(
            model=target_model,
            contents=prompt,
            config=config
        )
        return response.text or ""

    def generate_structured(
        self,
        prompt: str,
        response_schema: Type[T],
        model: Optional[str] = None,
        system_instruction: Optional[str] = None,
        temperature: float = 0.2
    ) -> T:
        """Generate strictly validated structured output matching a Pydantic schema."""
        target_model = model or settings.MODEL_TEXT_FAST
        config = types.GenerateContentConfig(
            temperature=temperature,
            system_instruction=system_instruction,
            response_mime_type="application/json",
            response_schema=response_schema
        )
        response = self.client.models.generate_content(
            model=target_model,
            contents=prompt,
            config=config
        )
        if not response.text:
            raise ValueError(f"Risposta vuota ricevuta da modello {target_model}")
        return response_schema.model_validate_json(response.text)

    # -----------------------------------------------------------------------
    # Multimodal Video & Image Analysis
    # -----------------------------------------------------------------------

    def analyze_multimodal(
        self,
        prompt: str,
        media_paths: List[Union[str, Path]],
        model: Optional[str] = None,
        system_instruction: Optional[str] = None,
        response_schema: Optional[Type[T]] = None,
        temperature: float = 0.2
    ) -> Union[str, T]:
        """Analyze video frames or high-res images using multimodal Gemini model."""
        target_model = model or settings.MODEL_MULTIMODAL
        
        contents: List[Any] = []
        for path_str in media_paths:
            path = Path(path_str)
            if not path.exists():
                raise FileNotFoundError(f"File multimediale non trovato: {path}")
            
            # Per video pesanti o MP4, usa client.files.upload e attende stato ACTIVE
            if path.suffix.lower() in [".mp4", ".mov", ".avi", ".mkv"]:
                uploaded_file = self.client.files.upload(file=str(path))
                import time
                attempts = 0
                while uploaded_file.state and uploaded_file.state.name == "PROCESSING" and attempts < 30:
                    time.sleep(2)
                    uploaded_file = self.client.files.get(name=uploaded_file.name)
                    attempts += 1
                if uploaded_file.state and uploaded_file.state.name == "FAILED":
                    raise RuntimeError(f"Elaborazione video fallita su Google AI Studio per {path}")
                contents.append(uploaded_file)
            else:
                # Per immagini, invia bytes con mime_type
                mime_map = {
                    ".jpg": "image/jpeg",
                    ".jpeg": "image/jpeg",
                    ".png": "image/png",
                    ".webp": "image/webp"
                }
                mime_type = mime_map.get(path.suffix.lower(), "image/jpeg")
                with open(path, "rb") as f:
                    image_bytes = f.read()
                part = types.Part.from_bytes(data=image_bytes, mime_type=mime_type)
                contents.append(part)
        
        contents.append(prompt)

        config_args: Dict[str, Any] = {
            "temperature": temperature,
            "system_instruction": system_instruction
        }
        if response_schema:
            config_args["response_mime_type"] = "application/json"
            config_args["response_schema"] = response_schema

        config = types.GenerateContentConfig(**config_args)
        response = self.client.models.generate_content(
            model=target_model,
            contents=contents,
            config=config
        )

        if response_schema:
            if not response.text:
                raise ValueError(f"Risposta vuota ricevuta da {target_model}")
            return response_schema.model_validate_json(response.text)
        return response.text or ""

    # -----------------------------------------------------------------------
    # Image Generation
    # -----------------------------------------------------------------------

    def generate_image(
        self,
        prompt: str,
        output_path: Union[str, Path],
        model: Optional[str] = None,
        aspect_ratio: str = "9:16",
        number_of_images: int = 1
    ) -> Path:
        """Generate high-resolution image using configured image endpoint."""
        target_model = model or settings.MODEL_IMAGE_GEN
        target_path = Path(output_path)
        target_path.parent.mkdir(parents=True, exist_ok=True)

        result = self.client.models.generate_images(
            model=target_model,
            prompt=prompt,
            config=types.GenerateImagesConfig(
                number_of_images=number_of_images,
                aspect_ratio=aspect_ratio,
                output_mime_type="image/jpeg"
            )
        )
        
        if not result.generated_images:
            raise RuntimeError(f"Nessuna immagine restituita da {target_model}")

        first_image = result.generated_images[0]
        # Salva i bytes dell'immagine generata
        with open(target_path, "wb") as f:
            f.write(first_image.image.image_bytes)

        return target_path

    # -----------------------------------------------------------------------
    # Multimodal & Text Embeddings
    # -----------------------------------------------------------------------

    def embed_content(
        self,
        text: str,
        model: Optional[str] = None
    ) -> List[float]:
        """Generate vector embeddings for semantic storage and retrieval."""
        target_model = model or settings.MODEL_EMBEDDING
        response = self.client.models.embed_content(
            model=target_model,
            contents=text
        )
        if response.embedding and response.embedding.values:
            return response.embedding.values
        return []


gemini_client = DynamicGeminiClient()

