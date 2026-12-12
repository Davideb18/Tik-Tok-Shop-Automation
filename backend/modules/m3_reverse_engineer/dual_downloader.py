"""Dual Downloader for TikTok Videos, Photo Mode Carousels, and Creator Profiles.

Solves the critical TikTok Photo Mode bottleneck:
- Standard `yt-dlp` only downloads `.mp3` audio on `/photo/` carousel posts.
- This router detects `/photo/` (or `image_post_info` in `#__UNIVERSAL_DATA_FOR_REHYDRATION__`)
  and downloads full-resolution, watermark-free slide JPEGs straight from TikTok CDN,
  while using `yt-dlp` for clean `.mp4` video streams.
- Also supports local file/folder ingestion and `@profile` post scraping.
"""

import hashlib
import json
import logging
import re
import shutil
from pathlib import Path
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field
import requests

from backend.config import settings
from backend.core import schemas

logger = logging.getLogger(__name__)

SESSION_STORAGE_PATH = settings.TIKTOK_SESSION_DIR / "storage_state.json"


class DownloadedPostMedia(BaseModel):
    source_url: str
    media_type: schemas.MediaType
    local_dir: str
    media_files: List[str] = Field(default_factory=list)
    caption: str = ""
    author_handle: str = ""
    music_title: str = ""
    views_count: int = 0
    likes_count: int = 0
    comments_count: int = 0
    shares_count: int = 0
    saves_count: int = 0


def parse_compact_count(raw_val: Any) -> int:
    """Convert TikTok compact counts ('14.2K', '1.3M', 850) into integer."""
    if isinstance(raw_val, (int, float)):
        return int(raw_val)
    if not raw_val:
        return 0
    s = str(raw_val).strip().upper().replace(",", ".")
    match = re.match(r"^([\d\.]+)\s*([KMB])?$", s)
    if not match:
        digits = re.sub(r"[^\d]", "", s)
        return int(digits) if digits else 0
    num = float(match.group(1))
    suffix = match.group(2)
    mult = {"K": 1_000, "M": 1_000_000, "B": 1_000_000_000}.get(suffix or "", 1)
    return int(num * mult)


class DualTikTokDownloader:
    """Unified downloader for TikTok `/photo/` carousels, `/video/` clips, and `@profiles`."""

    def __init__(self):
        settings.DOWNLOADS_DIR.mkdir(parents=True, exist_ok=True)

    # -----------------------------------------------------------------------
    # Pure JSON Rehydration Parser (Testable & Deterministic)
    # -----------------------------------------------------------------------

    @classmethod
    def parse_rehydration_payload(cls, html_or_json: str) -> Dict[str, Any]:
        """Extract slide CDN URLs, video URL, caption, and engagement stats from TikTok JSON."""
        raw_obj: Optional[Dict[str, Any]] = None

        # 1. Check if input is HTML containing #__UNIVERSAL_DATA_FOR_REHYDRATION__ or SIGI_STATE
        script_match = re.search(
            r'<script[^>]*id=["\'](?:__UNIVERSAL_DATA_FOR_REHYDRATION__|SIGI_STATE)["\'][^>]*>(.*?)</script>',
            html_or_json,
            flags=re.DOTALL | re.IGNORECASE,
        )
        candidate_text = script_match.group(1).strip() if script_match else html_or_json.strip()

        try:
            raw_obj = json.loads(candidate_text)
        except Exception:
            return {}

        item_struct = cls._find_item_struct(raw_obj)
        if not item_struct:
            return {}

        # Extract slide URLs if Photo Mode Carousel
        slide_urls: List[str] = []
        image_post = item_struct.get("imagePost") or item_struct.get("image_post_info") or {}
        images_list = image_post.get("images") or []
        for img_entry in images_list:
            if not isinstance(img_entry, dict):
                continue
            disp = (
                img_entry.get("display_image")
                or img_entry.get("displayImage")
                or img_entry.get("imageURL")
                or {}
            )
            url_list = disp.get("url_list") or disp.get("urlList") or []
            if url_list:
                slide_urls.append(url_list[0])

        # Extract video stream URL if Video
        video_info = item_struct.get("video") or {}
        video_url = video_info.get("downloadAddr") or video_info.get("playAddr") or ""
        if isinstance(video_url, dict):
            u_list = video_url.get("url_list") or video_url.get("urlList") or []
            video_url = u_list[0] if u_list else ""

        stats = item_struct.get("stats") or item_struct.get("statistics") or {}
        author = item_struct.get("author") or {}
        music = item_struct.get("music") or {}

        media_type = (
            schemas.MediaType.PHOTO_CAROUSEL
            if slide_urls
            else schemas.MediaType.VIDEO
        )

        return {
            "media_type": media_type,
            "slide_urls": slide_urls,
            "video_url": video_url,
            "caption": item_struct.get("desc") or "",
            "author_handle": (
                author.get("uniqueId") or author.get("unique_id") or ""
                if isinstance(author, dict) else str(author)
            ),
            "music_title": music.get("title") or "" if isinstance(music, dict) else "",
            "views_count": parse_compact_count(stats.get("playCount") or stats.get("play_count", 0)),
            "likes_count": parse_compact_count(stats.get("diggCount") or stats.get("digg_count", 0)),
            "comments_count": parse_compact_count(stats.get("commentCount") or stats.get("comment_count", 0)),
            "shares_count": parse_compact_count(stats.get("shareCount") or stats.get("share_count", 0)),
            "saves_count": parse_compact_count(stats.get("collectCount") or stats.get("collect_count", 0)),
        }

    @classmethod
    def _find_item_struct(cls, node: Any) -> Optional[Dict[str, Any]]:
        """Recursively locate `itemStruct` or `aweme_detail` inside TikTok's state tree."""
        if isinstance(node, dict):
            if "image_post_info" in node or "imagePost" in node:
                return node
            if "itemStruct" in node and isinstance(node["itemStruct"], dict):
                return node["itemStruct"]
            if "aweme_detail" in node and isinstance(node["aweme_detail"], dict):
                return node["aweme_detail"]
            if "desc" in node and ("video" in node or "stats" in node):
                return node
            for val in node.values():
                found = cls._find_item_struct(val)
                if found:
                    return found
        elif isinstance(node, list):
            for elem in node:
                found = cls._find_item_struct(elem)
                if found:
                    return found
        return None

    # -----------------------------------------------------------------------
    # Main Download Entry Point (Local Path OR Remote TikTok URL)
    # -----------------------------------------------------------------------

    async def download_post(
        self,
        url_or_path: str,
        product_id: str = "general"
    ) -> DownloadedPostMedia:
        """Download a TikTok Video or Photo Carousel cleanly into storage/downloads/."""
        post_hash = hashlib.sha256(url_or_path.encode()).hexdigest()[:10]
        target_dir = settings.DOWNLOADS_DIR / product_id / post_hash
        target_dir.mkdir(parents=True, exist_ok=True)

        # 1. Support local file or directory (for offline / local media ingestion)
        candidate_local = Path(url_or_path.replace("file://", ""))
        if candidate_local.exists():
            return self._ingest_local_media(candidate_local, target_dir, source_url=url_or_path)

        is_explicit_photo = "/photo/" in url_or_path.lower()

        # 2. If not explicitly /photo/, try yt-dlp first for clean MP4 video extraction
        if not is_explicit_photo:
            yt_res = self._try_ytdlp_video(url_or_path, target_dir)
            if yt_res and yt_res.media_files:
                return yt_res

        # 3. Playwright JSON Rehydration extractor (handles /photo/ carousels & fallback videos)
        pw_res = await self._download_via_playwright(url_or_path, target_dir)
        if pw_res and pw_res.media_files:
            return pw_res

        raise RuntimeError(
            f"Impossibile scaricare media da URL '{url_or_path}'. Verifica connessione o sessione TikTok."
        )

    def _ingest_local_media(
        self,
        local_path: Path,
        target_dir: Path,
        source_url: str
    ) -> DownloadedPostMedia:
        """Copy local video or folder of carousel slides into structured download directory."""
        copied: List[str] = []
        if local_path.is_dir():
            imgs = sorted(
                p for p in local_path.iterdir()
                if p.suffix.lower() in [".jpg", ".jpeg", ".png", ".webp"]
            )
            for idx, img in enumerate(imgs, 1):
                dst = target_dir / f"slide_{idx:02d}{img.suffix.lower()}"
                shutil.copy2(img, dst)
                copied.append(str(dst))
            if copied:
                return DownloadedPostMedia(
                    source_url=source_url,
                    media_type=schemas.MediaType.PHOTO_CAROUSEL,
                    local_dir=str(target_dir),
                    media_files=copied,
                )
            vids = sorted(p for p in local_path.iterdir() if p.suffix.lower() in [".mp4", ".mov"])
            if vids:
                dst = target_dir / f"video{vids[0].suffix.lower()}"
                shutil.copy2(vids[0], dst)
                return DownloadedPostMedia(
                    source_url=source_url,
                    media_type=schemas.MediaType.VIDEO,
                    local_dir=str(target_dir),
                    media_files=[str(dst)],
                )
        else:
            ext = local_path.suffix.lower()
            if ext in [".mp4", ".mov", ".mkv"]:
                dst = target_dir / f"video{ext}"
                shutil.copy2(local_path, dst)
                return DownloadedPostMedia(
                    source_url=source_url,
                    media_type=schemas.MediaType.VIDEO,
                    local_dir=str(target_dir),
                    media_files=[str(dst)],
                )
            elif ext in [".jpg", ".jpeg", ".png", ".webp"]:
                dst = target_dir / f"slide_01{ext}"
                shutil.copy2(local_path, dst)
                return DownloadedPostMedia(
                    source_url=source_url,
                    media_type=schemas.MediaType.PHOTO_CAROUSEL,
                    local_dir=str(target_dir),
                    media_files=[str(dst)],
                )

        raise FileNotFoundError(f"Nessun file multimediale valido trovato in {local_path}")

    def _try_ytdlp_video(self, url: str, target_dir: Path) -> Optional[DownloadedPostMedia]:
        """Attempt clean MP4 video download via yt-dlp Python library."""
        try:
            import yt_dlp

            out_tmpl = str(target_dir / "video.%(ext)s")
            ydl_opts = {
                "outtmpl": out_tmpl,
                "format": "mp4/bestvideo[ext=mp4]+bestaudio[ext=m4a]/best",
                "quiet": True,
                "no_warnings": True,
                "noplaylist": True,
            }
            with yt_dlp.YoutubeDL(ydl_opts) as ydl:
                info = ydl.extract_info(url, download=True)
                if not info:
                    return None

                # Se yt-dlp ha scaricato solo una traccia audio (.mp3/.m4a), è un Photo Mode Carousel!
                video_files = [
                    str(p) for p in target_dir.glob("video.*")
                    if p.suffix.lower() in [".mp4", ".mov", ".webm", ".mkv"]
                ]
                if not video_files:
                    return None

                return DownloadedPostMedia(
                    source_url=url,
                    media_type=schemas.MediaType.VIDEO,
                    local_dir=str(target_dir),
                    media_files=video_files,
                    caption=info.get("description") or info.get("title") or "",
                    author_handle=info.get("uploader_id") or info.get("uploader") or "",
                    music_title=info.get("track") or "",
                    views_count=int(info.get("view_count") or 0),
                    likes_count=int(info.get("like_count") or 0),
                    comments_count=int(info.get("comment_count") or 0),
                    shares_count=int(info.get("repost_count") or 0),
                )
        except Exception as e:
            logger.info(f"yt-dlp skip/fallback per {url}: {e}")
            return None

    async def _download_via_playwright(
        self,
        url: str,
        target_dir: Path
    ) -> Optional[DownloadedPostMedia]:
        """Extract unwatermarked carousel slides or video via Playwright JSON state."""
        from playwright.async_api import async_playwright

        try:
            async with async_playwright() as p:
                browser = await p.chromium.launch(headless=True)
                ctx_kwargs: Dict[str, Any] = {
                    "user_agent": (
                        "Mozilla/5.0 (Macintosh; Intel Mac OS X 14_4) "
                        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
                    )
                }
                if SESSION_STORAGE_PATH.exists():
                    ctx_kwargs["storage_state"] = str(SESSION_STORAGE_PATH)

                context = await browser.new_context(**ctx_kwargs)
                page = await context.new_page()
                await page.goto(url, wait_until="domcontentloaded", timeout=25000)
                html = await page.content()
                await browser.close()

            parsed = self.parse_rehydration_payload(html)
            if not parsed:
                return None

            saved_files: List[str] = []
            if parsed["media_type"] == schemas.MediaType.PHOTO_CAROUSEL:
                for idx, s_url in enumerate(parsed["slide_urls"], 1):
                    r = requests.get(s_url, timeout=12)
                    if r.status_code == 200:
                        slide_path = target_dir / f"slide_{idx:02d}.jpg"
                        slide_path.write_bytes(r.content)
                        saved_files.append(str(slide_path))
            elif parsed.get("video_url"):
                r = requests.get(parsed["video_url"], timeout=20)
                if r.status_code == 200:
                    vid_path = target_dir / "video.mp4"
                    vid_path.write_bytes(r.content)
                    saved_files.append(str(vid_path))

            if not saved_files:
                return None

            return DownloadedPostMedia(
                source_url=url,
                media_type=parsed["media_type"],
                local_dir=str(target_dir),
                media_files=saved_files,
                caption=parsed.get("caption", ""),
                author_handle=parsed.get("author_handle", ""),
                music_title=parsed.get("music_title", ""),
                views_count=parsed.get("views_count", 0),
                likes_count=parsed.get("likes_count", 0),
                comments_count=parsed.get("comments_count", 0),
                shares_count=parsed.get("shares_count", 0),
                saves_count=parsed.get("saves_count", 0),
            )
        except Exception as e:
            logger.warning(f"Playwright download fallito su {url}: {e}")
            return None

    # -----------------------------------------------------------------------
    # Creator Profile Scraper (@username -> recent posts & views)
    # -----------------------------------------------------------------------

    async def scrape_profile_posts(
        self,
        profile_handle: str,
        max_posts: int = 5
    ) -> List[Dict[str, Any]]:
        """Discover recent video and photo posts from a TikTok profile (@username)."""
        from playwright.async_api import async_playwright

        clean_handle = profile_handle.strip().lstrip("@")
        if clean_handle.startswith("http"):
            profile_url = clean_handle
        else:
            profile_url = f"https://www.tiktok.com/@{clean_handle}"

        discovered: List[Dict[str, Any]] = []
        try:
            async with async_playwright() as p:
                browser = await p.chromium.launch(headless=True)
                ctx_kwargs: Dict[str, Any] = {
                    "user_agent": (
                        "Mozilla/5.0 (Macintosh; Intel Mac OS X 14_4) "
                        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
                    )
                }
                if SESSION_STORAGE_PATH.exists():
                    ctx_kwargs["storage_state"] = str(SESSION_STORAGE_PATH)
                context = await browser.new_context(**ctx_kwargs)
                page = await context.new_page()
                await page.goto(profile_url, wait_until="domcontentloaded", timeout=25000)

                anchors = await page.query_selector_all("a[href*='/video/'], a[href*='/photo/']")
                for a in anchors[:max_posts]:
                    href = await a.get_attribute("href") or ""
                    text = (await a.inner_text() or "").strip()
                    views = parse_compact_count(text)
                    m_type = "PHOTO_CAROUSEL" if "/photo/" in href else "VIDEO"
                    if href:
                        discovered.append({
                            "url": href,
                            "media_type": m_type,
                            "views_count": views,
                        })
                await browser.close()
        except Exception as e:
            logger.warning(f"Impossibile leggere profilo {profile_url}: {e}")

        return discovered


dual_downloader = DualTikTokDownloader()
