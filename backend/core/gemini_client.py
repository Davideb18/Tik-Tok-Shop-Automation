"""Unified Google GenAI SDK Client Wrapper (2026 Multimodal Stack).

Supports:
1. Text & Deep Reasoning (`MODEL_TEXT_FAST`, `MODEL_REASONING_PRO`).
2. Multimodal Video & Image Frame Reverse Engineering (`MODEL_MULTIMODAL`).
3. Nano Banana Reference-Conditioned Image Generation & Virtual Try-On
   (`gemini-3-pro-image` / `gemini-3.1-flash-image` via `response_modalities=["IMAGE", "TEXT"]`).
4. Veo 3.1 / Gemini Omni Image-to-Video & Text-to-Video Fragment Synthesis
   (`client.models.generate_videos` with async operation polling).
"""

import logging
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Type, TypeVar, Union
from pydantic import BaseModel
from google import genai
from google.genai import types

from backend.config import settings

logger = logging.getLogger(__name__)
T = TypeVar("T", bound=BaseModel)


def _guess_mime_type(path: Path) -> str:
    mime_map = {
        ".jpg": "image/jpeg",
        ".jpeg": "image/jpeg",
        ".png": "image/png",
        ".webp": "image/webp",
        ".mp4": "video/mp4",
        ".mov": "video/quicktime",
    }
    return mime_map.get(path.suffix.lower(), "image/jpeg")


class DynamicGeminiClient:
    """Enterprise client for Google AI Studio with Nano Banana & Veo 3.1 support."""

    def __init__(self, api_key: Optional[str] = None):
        self._explicit_key = api_key is not None
        self.api_key = api_key if api_key is not None else settings.GEMINI_API_KEY
        self._client: Optional[genai.Client] = None

    @property
    def client(self) -> genai.Client:
        """Lazy initialization of Google GenAI Client (re-reads settings if updated)."""
        active_key = self.api_key if self._explicit_key else (self.api_key or settings.GEMINI_API_KEY)
        if not self._client:
            if not active_key:
                raise ValueError(
                    "GEMINI_API_KEY non configurata. Inserisci la chiave API nel file .env "
                    "(https://aistudio.google.com/apikey)."
                )
            self._client = genai.Client(api_key=active_key)
        return self._client

    # -----------------------------------------------------------------------
    # 1. Text & Structured Reasoning
    # -----------------------------------------------------------------------

    def generate_text(
        self,
        prompt: str,
        model: Optional[str] = None,
        system_instruction: Optional[str] = None,
        temperature: float = 0.7,
        max_output_tokens: Optional[int] = None
    ) -> str:
        target_model = model or settings.MODEL_TEXT_FAST
        config = types.GenerateContentConfig(
            temperature=temperature,
            system_instruction=system_instruction,
            max_output_tokens=max_output_tokens,
        )
        try:
            response = self.client.models.generate_content(
                model=target_model,
                contents=prompt,
                config=config,
            )
        except Exception as e:
            if any(code in str(e) for code in ["503", "429", "UNAVAILABLE", "RESOURCE_EXHAUSTED"]) and target_model != settings.MODEL_TEXT_FAST:
                logger.warning(f"Modello {target_model} occupato ({e}), fallback automatico su {settings.MODEL_TEXT_FAST}")
                response = self.client.models.generate_content(
                    model=settings.MODEL_TEXT_FAST,
                    contents=prompt,
                    config=config,
                )
            else:
                raise
        return response.text or ""

    def generate_structured(
        self,
        prompt: str,
        response_schema: Type[T],
        model: Optional[str] = None,
        system_instruction: Optional[str] = None,
        temperature: float = 0.25
    ) -> T:
        target_model = model or settings.MODEL_TEXT_FAST
        config = types.GenerateContentConfig(
            temperature=temperature,
            system_instruction=system_instruction,
            response_mime_type="application/json",
            response_schema=response_schema,
        )
        try:
            response = self.client.models.generate_content(
                model=target_model,
                contents=prompt,
                config=config,
            )
        except Exception as e:
            if any(code in str(e) for code in ["503", "429", "UNAVAILABLE", "RESOURCE_EXHAUSTED"]) and target_model != settings.MODEL_TEXT_FAST:
                logger.warning(f"Modello {target_model} occupato ({e}), fallback automatico su {settings.MODEL_TEXT_FAST}")
                response = self.client.models.generate_content(
                    model=settings.MODEL_TEXT_FAST,
                    contents=prompt,
                    config=config,
                )
            else:
                raise
        if not response.text:
            raise ValueError(f"Risposta vuota ricevuta da modello {target_model}")
        return response_schema.model_validate_json(response.text)

    # -----------------------------------------------------------------------
    # 2. Multimodal Video & Image Analysis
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
        target_model = model or settings.MODEL_MULTIMODAL
        contents: List[Any] = []

        for path_str in media_paths:
            path = Path(path_str)
            if not path.exists():
                raise FileNotFoundError(f"File multimediale non trovato: {path}")

            if path.suffix.lower() in [".mp4", ".mov", ".avi", ".mkv"]:
                uploaded_file = self.client.files.upload(file=str(path))
                attempts = 0
                while uploaded_file.state and uploaded_file.state.name == "PROCESSING" and attempts < 40:
                    time.sleep(2)
                    uploaded_file = self.client.files.get(name=uploaded_file.name)
                    attempts += 1
                if uploaded_file.state and uploaded_file.state.name == "FAILED":
                    raise RuntimeError(f"Elaborazione video fallita su Google AI Studio per {path}")
                contents.append(uploaded_file)
            else:
                image_bytes = path.read_bytes()
                contents.append(types.Part.from_bytes(data=image_bytes, mime_type=_guess_mime_type(path)))

        contents.append(prompt)

        config_args: Dict[str, Any] = {
            "temperature": temperature,
            "system_instruction": system_instruction,
        }
        if response_schema:
            config_args["response_mime_type"] = "application/json"
            config_args["response_schema"] = response_schema

        try:
            response = self.client.models.generate_content(
                model=target_model,
                contents=contents,
                config=types.GenerateContentConfig(**config_args),
            )
        except Exception as e:
            if any(code in str(e) for code in ["503", "429", "UNAVAILABLE", "RESOURCE_EXHAUSTED"]) and target_model != settings.MODEL_TEXT_FAST:
                logger.warning(f"Modello multimodale {target_model} occupato ({e}), fallback su {settings.MODEL_TEXT_FAST}")
                response = self.client.models.generate_content(
                    model=settings.MODEL_TEXT_FAST,
                    contents=contents,
                    config=types.GenerateContentConfig(**config_args),
                )
            else:
                raise
        if response_schema:
            if not response.text:
                raise ValueError(f"Risposta vuota ricevuta da {target_model}")
            return response_schema.model_validate_json(response.text)
        return response.text or ""

    # -----------------------------------------------------------------------
    # 2b. Native Gemini Neural TTS (`gemini-3.8-flash-tts`, Free Tier 10 RPD)
    # -----------------------------------------------------------------------

    def generate_speech_pcm(
        self,
        text: str,
        voice_name: str = "Aoede",
        model: Optional[str] = None,
    ) -> bytes:
        """Synthesize natural human speech via native Gemini TTS (returns 24kHz 16-bit mono PCM)."""
        target_model = model or settings.MODEL_TTS
        cfg = types.GenerateContentConfig(
            response_modalities=["AUDIO"],
            speech_config=types.SpeechConfig(
                voice_config=types.VoiceConfig(
                    prebuilt_voice_config=types.PrebuiltVoiceConfig(
                        voice_name=voice_name
                    )
                )
            ),
        )
        prompt = (
            "Leggi questa battuta breve per un video TikTok italiano con tono naturale, "
            f"spontaneo e dinamico (non robotico):\n{text}"
        )
        response = self.client.models.generate_content(
            model=target_model,
            contents=prompt,
            config=cfg,
        )
        for candidate in (response.candidates or []):
            if not candidate.content:
                continue
            for part in (candidate.content.parts or []):
                inline = getattr(part, "inline_data", None)
                if inline and inline.data:
                    return bytes(inline.data)
        raise RuntimeError(f"Nessun flusso audio restituito da {target_model}")

    # -----------------------------------------------------------------------
    # 3. Nano Banana Image Generation & Reference-Conditioned Editing / Try-On
    # -----------------------------------------------------------------------

    def generate_image_with_references(
        self,
        prompt: str,
        output_path: Union[str, Path],
        reference_images: Optional[List[Union[str, Path]]] = None,
        model: Optional[str] = None,
        aspect_ratio: str = "9:16"
    ) -> Path:
        """Generate photorealistic 9:16 image using Nano Banana (`gemini-3-pro-image` / `gemini-3.1-flash-image`).

        Supports passing real product photos (Virtual Try-On) or real app UI screenshots
        (creator holding iPhone showing exact app screen) directly in `contents`.
        """
        use_pro = bool(reference_images)
        target_model = model or (settings.MODEL_IMAGE_PRO if use_pro else settings.MODEL_IMAGE_GEN)
        target_path = Path(output_path)
        target_path.parent.mkdir(parents=True, exist_ok=True)

        # If model is a native Gemini Image (Nano Banana) endpoint, call generate_content with IMAGE modality
        if "gemini" in target_model.lower() or "banana" in target_model.lower():
            contents: List[Any] = []
            for ref in (reference_images or []):
                ref_p = Path(ref)
                if ref_p.exists():
                    contents.append(
                        types.Part.from_bytes(data=ref_p.read_bytes(), mime_type=_guess_mime_type(ref_p))
                    )
            contents.append(prompt)

            cfg_kwargs: Dict[str, Any] = {"response_modalities": ["IMAGE", "TEXT"]}
            if hasattr(types, "ImageConfig"):
                cfg_kwargs["image_config"] = types.ImageConfig(aspect_ratio=aspect_ratio)

            response = self.client.models.generate_content(
                model=target_model,
                contents=contents,
                config=types.GenerateContentConfig(**cfg_kwargs),
            )
            for candidate in (response.candidates or []):
                if not candidate.content:
                    continue
                for part in (candidate.content.parts or []):
                    if getattr(part, "inline_data", None) and part.inline_data.data:
                        target_path.write_bytes(part.inline_data.data)
                        return target_path
            raise RuntimeError(f"Nessun blocco immagine restituito dal modello Nano Banana '{target_model}'.")

        # Fallback for standalone Imagen-style endpoints
        return self.generate_image(prompt=prompt, output_path=target_path, model=target_model, aspect_ratio=aspect_ratio)

    def generate_image(
        self,
        prompt: str,
        output_path: Union[str, Path],
        model: Optional[str] = None,
        aspect_ratio: str = "9:16",
        number_of_images: int = 1
    ) -> Path:
        """Generate image routing automatically to Nano Banana or standalone generate_images."""
        target_model = model or settings.MODEL_IMAGE_GEN
        if "gemini" in target_model.lower():
            return self.generate_image_with_references(
                prompt=prompt,
                output_path=output_path,
                reference_images=None,
                model=target_model,
                aspect_ratio=aspect_ratio,
            )

        target_path = Path(output_path)
        target_path.parent.mkdir(parents=True, exist_ok=True)
        result = self.client.models.generate_images(
            model=target_model,
            prompt=prompt,
            config=types.GenerateImagesConfig(
                number_of_images=number_of_images,
                aspect_ratio=aspect_ratio,
                output_mime_type="image/jpeg",
            ),
        )
        if not result.generated_images:
            raise RuntimeError(f"Nessuna immagine restituita da {target_model}")
        target_path.write_bytes(result.generated_images[0].image.image_bytes)
        return target_path

    # -----------------------------------------------------------------------
    # 4. Veo 3.1 / Gemini Video Fragment Synthesis (Image-to-Video & Text-to-Video)
    # -----------------------------------------------------------------------

    def generate_video_clip(
        self,
        prompt: str,
        output_mp4_path: Union[str, Path],
        start_image_path: Optional[Union[str, Path]] = None,
        model: Optional[str] = None,
        aspect_ratio: str = "9:16",
        poll_interval_sec: int = 6,
        max_wait_sec: int = 240
    ) -> Path:
        """Generate a photorealistic 9:16 MP4 video fragment via Google Veo (`generate_videos`)."""
        target_model = model or settings.MODEL_VIDEO_GEN
        out_path = Path(output_mp4_path)
        out_path.parent.mkdir(parents=True, exist_ok=True)

        image_input = None
        if start_image_path and Path(start_image_path).exists():
            sp = Path(start_image_path)
            image_input = types.Image(
                image_bytes=sp.read_bytes(),
                mime_type=_guess_mime_type(sp),
            )

        vid_cfg = types.GenerateVideosConfig(
            aspect_ratio=aspect_ratio,
            number_of_videos=1,
        )
        operation = self.client.models.generate_videos(
            model=target_model,
            prompt=prompt,
            image=image_input,
            config=vid_cfg,
        )

        elapsed = 0
        while not operation.done and elapsed < max_wait_sec:
            time.sleep(poll_interval_sec)
            elapsed += poll_interval_sec
            operation = self.client.operations.get(operation)

        if not operation.done:
            raise TimeoutError(f"Timeout ({max_wait_sec}s) generazione video su {target_model}")

        if not operation.response or not operation.response.generated_videos:
            raise RuntimeError(f"Nessun video generato da {target_model}")

        gen_vid = operation.response.generated_videos[0]
        self.client.files.download(file=gen_vid.video)
        gen_vid.video.save(str(out_path))
        return out_path

    # -----------------------------------------------------------------------
    # 5. Embeddings
    # -----------------------------------------------------------------------

    def embed_content(self, text: str, model: Optional[str] = None) -> List[float]:
        target_model = model or settings.MODEL_EMBEDDING
        response = self.client.models.embed_content(model=target_model, contents=text)
        if response.embedding and response.embedding.values:
            return response.embedding.values
        return []


gemini_client = DynamicGeminiClient()
