"""Anti-Shadowban Delivery Packager & Telegram Dispatcher (Modulo 6).

Assembles ready-to-publish TikTok bundles (uncompressed 1080x1920 slides or H.264 MP4,
Italian SEO caption, hashtags, trending audio cue, and 10-second mobile checklist)
for both Dashboard ZIP download and personal Telegram Bot delivery.
"""

import json
import logging
import zipfile
from pathlib import Path
from typing import Any, Dict, List, Optional
import requests

from backend.config import settings
from backend.core import schemas
from backend.core.database import update_campaign_status

logger = logging.getLogger(__name__)


class DeliveryPackager:
    """Builds mobile-ready publishing bundles and dispatches via Telegram Bot API."""

    def build_package(
        self,
        campaign_id: str,
        blueprint: schemas.CampaignBlueprint,
        selected_format: schemas.CampaignFormat,
        media_files: List[Path],
        package_dir: Path,
        audio_path: Optional[Path] = None,
        subtitle_path: Optional[Path] = None,
        auto_send_telegram: bool = False
    ) -> schemas.DeliveryPackage:
        """Write manifest, mobile publishing checklist, and ZIP archive."""
        package_dir = Path(package_dir)
        package_dir.mkdir(parents=True, exist_ok=True)

        if blueprint.campaign_mode == schemas.CampaignMode.TIKTOK_SHOP:
            checklist = [
                "1. Salva i file dal pacchetto nel Rullino iPhone/Android senza comprimerli.",
                "2. Apri l'app TikTok ufficiale -> '+' -> Carica media.",
                f"3. Seleziona in app il suono in trend consigliato ({blueprint.suggested_trending_audio or 'Trending Beat'}) a volume 8-12%.",
                "4. Tocca 'Aggiungi link' -> 'Prodotto' -> Seleziona il prodotto esatto per attivare il Carrello Arancione.",
                "5. Attiva il toggle 'Contenuto generato con IA' se richiesto dalle linee guida TikTok Shop.",
                "6. Incolla la caption SEO con hashtag italiani e pubblica.",
            ]
        else:
            checklist = [
                "1. Salva le slide 1080x1920 o il video MP4 nel Rullino dello smartphone.",
                "2. Apri l'app TikTok ufficiale -> '+' -> Carica media (Modalità Foto per caroselli, Video per MP4).",
                f"3. Aggiungi in app una traccia estiva in trend ({blueprint.suggested_trending_audio or 'Summer Chill Trend'}) a volume 12%.",
                "4. Incolla la caption SEO (NON inserire link esterni forzati nei commenti fissati nelle prime 2 ore).",
                "5. Rispondi ai primi commenti chiedendo 'Di che fototipo sei?' per spingere i segnali algoritmici FYP.",
            ]

        caption = blueprint.seo_caption or blueprint.title_hook
        hashtags = blueprint.hashtags or ["#perte", "#italia"]

        pkg = schemas.DeliveryPackage(
            campaign_id=campaign_id,
            product_id=blueprint.product_id,
            campaign_mode=blueprint.campaign_mode,
            format=selected_format,
            media_file_paths=[str(p) for p in media_files],
            audio_file_path=str(audio_path) if audio_path else None,
            subtitle_file_path=str(subtitle_path) if subtitle_path else None,
            seo_title=blueprint.title_hook,
            caption_text=caption,
            hashtags=hashtags,
            suggested_audio_title=blueprint.suggested_trending_audio or "Trending TikTok Italia Audio",
            publishing_checklist=checklist,
            affiliate_linking_checklist=checklist,
            telegram_delivered=False,
        )

        # Write human-readable publishing guide + JSON manifest
        guide_lines = [
            f"=== PACCHETTO PRONTO TIKTOK ({pkg.campaign_mode.value} - {pkg.format.value}) ===",
            f"Campaign ID: {campaign_id}",
            f"Hook Principale: {pkg.seo_title}",
            "",
            "--- CAPTION PRONTA COPIA-INCOLLA ---",
            f"{pkg.caption_text}\n{' '.join(pkg.hashtags)}",
            "",
            f"--- AUDIO IN TREND DA SELEZIONARE IN APP ---",
            pkg.suggested_audio_title,
            "",
            "--- CHECKLIST ANTI-SHADOWBAN (15 SECONDI DA SMARTPHONE) ---",
            *checklist,
        ]
        (package_dir / "PUBLISHING_GUIDE_IT.txt").write_text("\n".join(guide_lines), encoding="utf-8")
        (package_dir / "manifest.json").write_text(
            json.dumps(pkg.model_dump(), indent=2, ensure_ascii=False),
            encoding="utf-8",
        )

        # Create downloadable ZIP archive for React Dashboard
        zip_path = package_dir / f"tiktok_package_{campaign_id[:8]}.zip"
        with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
            for mf in media_files:
                if Path(mf).exists():
                    zf.write(mf, arcname=Path(mf).name)
            if subtitle_path and Path(subtitle_path).exists():
                zf.write(subtitle_path, arcname=Path(subtitle_path).name)
            zf.write(package_dir / "PUBLISHING_GUIDE_IT.txt", arcname="PUBLISHING_GUIDE_IT.txt")
            zf.write(package_dir / "manifest.json", arcname="manifest.json")

        if auto_send_telegram and settings.TELEGRAM_BOT_TOKEN and settings.TELEGRAM_CHAT_ID:
            pkg.telegram_delivered = self.send_to_telegram(pkg)
            if pkg.telegram_delivered:
                update_campaign_status(campaign_id, schemas.CampaignStatus.DELIVERED.value)

        return pkg

    def send_to_telegram(self, pkg: schemas.DeliveryPackage) -> bool:
        """Send ready caption + uncompressed media documents to configured Telegram Bot."""
        if not settings.TELEGRAM_BOT_TOKEN or not settings.TELEGRAM_CHAT_ID:
            logger.info("Telegram non configurato (.env vuoto): skip invio remoto.")
            return False

        base_api = f"https://api.telegram.org/bot{settings.TELEGRAM_BOT_TOKEN}"
        msg_text = (
            f"🚀 *Pacchetto TikTok Pronto* (`{pkg.campaign_mode.value}`)\n\n"
            f"*Hook:* {pkg.seo_title}\n\n"
            f"*Caption Copia-Incolla:*\n{pkg.caption_text}\n{' '.join(pkg.hashtags)}\n\n"
            f"🎵 *Audio in app:* {pkg.suggested_audio_title}"
        )

        try:
            r_msg = requests.post(
                f"{base_api}/sendMessage",
                json={
                    "chat_id": settings.TELEGRAM_CHAT_ID,
                    "text": msg_text,
                    "parse_mode": "Markdown",
                },
                timeout=15,
            )
            if r_msg.status_code != 200:
                logger.warning(f"Telegram sendMessage HTTP {r_msg.status_code}: {r_msg.text}")
                return False

            # Send uncompressed files via sendDocument so iOS/Android saves full 1080x1920 quality
            for fpath in pkg.media_file_paths:
                p = Path(fpath)
                if not p.exists():
                    continue
                with open(p, "rb") as fp:
                    requests.post(
                        f"{base_api}/sendDocument",
                        data={"chat_id": settings.TELEGRAM_CHAT_ID},
                        files={"document": (p.name, fp)},
                        timeout=30,
                    )
            return True
        except Exception as e:
            logger.warning(f"Errore consegna Telegram: {e}")
            return False


delivery_packager = DeliveryPackager()
