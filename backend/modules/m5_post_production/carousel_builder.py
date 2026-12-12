"""Native CapCut / TikTok Safe-Area Carousel & Frame Text Renderer (1080x1920, 9:16).

ZERO FAKE BOT ARTIFACTS:
- NO `1/6 ->` slide counters (TikTok renders its own native slide pill & bottom dots).
- NO PowerPoint cards or cluttered banners.

Supports authentic creator typography styles matching real viral TikToks:
1. `TIKTOK_CLASSIC_STROKE` (Default — exact CapCut/TikTok Proxima/Arial bold white text
   with smooth black stroke centered cleanly on the frame, identical to `112.mp4` & `16 TOP.mp4`).
2. `TIKTOK_PILL_WHITE` (Clean single rounded white pill per line + dark text).
3. `TIKTOK_PILL_YELLOW` (Clean #FFDE00 highlight pill per line + dark text).
"""

from pathlib import Path
from typing import List, Optional
from PIL import Image, ImageDraw, ImageFont, ImageOps

from backend.core import schemas

CANVAS_W = 1080
CANVAS_H = 1920

SAFE_TOP = 180
SAFE_BOTTOM = 380
SAFE_LEFT = 80
SAFE_RIGHT = 136
SAFE_MAX_X = CANVAS_W - SAFE_RIGHT    # 944
SAFE_MAX_Y = CANVAS_H - SAFE_BOTTOM   # 1540
MAX_TEXT_WIDTH = SAFE_MAX_X - SAFE_LEFT  # 864 px


def load_creator_font(size: int, bold: bool = True) -> ImageFont.FreeTypeFont:
    """Load clean bold sans-serif font matching TikTok/CapCut native look."""
    candidates = (
        [
            "/System/Library/Fonts/Supplemental/Arial Rounded Bold.ttf",
            "/System/Library/Fonts/Supplemental/Arial Bold.ttf",
            "/System/Library/Fonts/HelveticaNeue.ttc",
            "/Library/Fonts/Arial Bold.ttf",
        ]
        if bold
        else [
            "/System/Library/Fonts/Supplemental/Arial.ttf",
            "/System/Library/Fonts/HelveticaNeue.ttc",
        ]
    )
    for p in candidates:
        if Path(p).exists():
            try:
                return ImageFont.truetype(p, size=size)
            except Exception:
                continue
    return ImageFont.load_default()


def wrap_text_to_pixel_width(
    text: str,
    font: ImageFont.FreeTypeFont,
    max_width: int,
    draw: ImageDraw.ImageDraw
) -> List[str]:
    """Word-wrap text so no line exceeds `max_width` pixels."""
    words = (text or "").strip().split()
    if not words:
        return []

    lines: List[str] = []
    current = words[0]
    for word in words[1:]:
        trial = f"{current} {word}"
        bbox = draw.textbbox((0, 0), trial, font=font)
        if (bbox[2] - bbox[0]) <= max_width:
            current = trial
        else:
            lines.append(current)
            current = word
    lines.append(current)
    return lines


def draw_tiktok_overlay_text(
    canvas_rgba: Image.Image,
    text: str,
    text_style: str = "TIKTOK_CLASSIC_STROKE",
    vertical_zone: str = "CENTER_MID",
    font_size: int = 52
) -> Image.Image:
    """Render authentic CapCut/TikTok text onto a 1080x1920 RGBA frame without fake clutter.

    Args:
        vertical_zone: 'UPPER_HOOK' (y~260) | 'CENTER_MID' (y~940) | 'LOWER_SAFE' (y~1280)
    """
    clean_txt = (text or "").strip()
    if not clean_txt:
        return canvas_rgba

    overlay = Image.new("RGBA", (CANVAS_W, CANVAS_H), (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)
    font = load_creator_font(font_size, bold=True)

    lines = wrap_text_to_pixel_width(clean_txt, font, MAX_TEXT_WIDTH - 40, draw)
    if not lines:
        return canvas_rgba

    line_step = font_size + 18
    block_h = len(lines) * line_step

    z = (vertical_zone or "CENTER_MID").upper()
    if z == "UPPER_HOOK":
        y_cursor = max(SAFE_TOP + 60, 260)
    elif z == "LOWER_SAFE":
        y_cursor = min(1300, SAFE_MAX_Y - block_h - 30)
    else:
        y_cursor = max(SAFE_TOP + 80, min((CANVAS_H // 2) - (block_h // 2), SAFE_MAX_Y - block_h - 40))

    center_x = CANVAS_W // 2  # True visual horizontal center (safe within 80..944)
    style = (text_style or "TIKTOK_CLASSIC_STROKE").upper()

    for line in lines:
        bbox = draw.textbbox((0, 0), line, font=font)
        tw = bbox[2] - bbox[0]
        th = bbox[3] - bbox[1]
        lx = max(SAFE_LEFT, min(center_x - tw // 2, SAFE_MAX_X - tw))

        if style in ["TIKTOK_CLASSIC_STROKE", "TIKTOK_OUTLINE_BOLD"]:
            # Soft subtle drop shadow + crisp black stroke + pure white fill (exact CapCut/TikTok Classic look)
            draw.text(
                (lx + 2, y_cursor + 3),
                line,
                font=font,
                fill=(0, 0, 0, 140),
                stroke_width=6,
                stroke_fill=(0, 0, 0, 140),
            )
            draw.text(
                (lx, y_cursor),
                line,
                font=font,
                fill=(255, 255, 255, 255),
                stroke_width=5,
                stroke_fill=(10, 10, 14, 255),
            )
            y_cursor += line_step
        else:
            pill_bg = (255, 222, 0, 248) if "YELLOW" in style else (255, 255, 255, 248)
            fg_col = (15, 15, 18, 255)
            pad_x, pad_y = 22, 12
            draw.rounded_rectangle(
                [
                    max(SAFE_LEFT - 10, lx - pad_x),
                    y_cursor + bbox[1] - pad_y,
                    min(SAFE_MAX_X + 10, lx + tw + pad_x),
                    y_cursor + bbox[3] + pad_y,
                ],
                radius=18,
                fill=pill_bg,
            )
            draw.text((lx, y_cursor), line, font=font, fill=fg_col)
            y_cursor += th + (pad_y * 2) + 6

    return Image.alpha_composite(canvas_rgba, overlay)


class CarouselSlideBuilder:
    """Renders clean, organic-looking 1080x1920 TikTok Photo Mode slides."""

    def render_carousel(
        self,
        base_image_paths: List[Path],
        slides: List[schemas.PlannedSlide],
        output_dir: Path
    ) -> List[Path]:
        output_dir = Path(output_dir)
        output_dir.mkdir(parents=True, exist_ok=True)
        rendered_paths: List[Path] = []

        for idx, (base_path, slide_cfg) in enumerate(zip(base_image_paths, slides), 1):
            out_file = output_dir / f"carousel_slide_{idx:02d}.jpg"
            self.render_single_slide(
                base_image_path=base_path,
                headline=slide_cfg.text_headline,
                subheadline=slide_cfg.text_subheadline,
                text_style=slide_cfg.text_style,
                slide_index=idx,
                total_slides=len(slides),
                output_path=out_file,
            )
            rendered_paths.append(out_file)

        return rendered_paths

    def render_single_slide(
        self,
        base_image_path: Path,
        headline: str,
        subheadline: Optional[str],
        text_style: str,
        slide_index: int,
        total_slides: int,
        output_path: Path
    ) -> Path:
        """Overlay clean TikTok native text onto a photorealistic 1080x1920 frame (zero fake counters!)."""
        with Image.open(base_image_path) as im:
            canvas = ImageOps.fit(im.convert("RGBA"), (CANVAS_W, CANVAS_H), method=Image.Resampling.LANCZOS)

        # Alternate natural vertical placement slightly so slides feel hand-placed by a human creator
        zone = "UPPER_HOOK" if slide_index == 1 else ("LOWER_SAFE" if slide_index % 2 == 0 else "CENTER_MID")
        canvas = draw_tiktok_overlay_text(
            canvas_rgba=canvas,
            text=headline,
            text_style=text_style or "TIKTOK_CLASSIC_STROKE",
            vertical_zone=zone,
            font_size=52 if slide_index == 1 else 46,
        )

        if subheadline and subheadline.strip():
            sub_zone = "LOWER_SAFE" if zone != "LOWER_SAFE" else "UPPER_HOOK"
            canvas = draw_tiktok_overlay_text(
                canvas_rgba=canvas,
                text=subheadline,
                text_style="TIKTOK_CLASSIC_STROKE",
                vertical_zone=sub_zone,
                font_size=36,
            )

        output_path.parent.mkdir(parents=True, exist_ok=True)
        canvas.convert("RGB").save(output_path, format="JPEG", quality=95)
        return output_path


carousel_builder = CarouselSlideBuilder()
