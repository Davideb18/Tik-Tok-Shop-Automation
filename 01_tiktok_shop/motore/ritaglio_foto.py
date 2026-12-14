"""Ottimizzazione e ritaglio foto prodotto da screenshot iPhone TikTok Shop via macOS sips (zero dipendenze)."""

from __future__ import annotations

from pathlib import Path
import re
import shutil
import subprocess
from typing import Optional, Tuple


def dimensioni_immagine(percorso: Path) -> Optional[Tuple[int, int]]:
    if not percorso.exists():
        return None
    try:
        ris = subprocess.run(
            ["/usr/bin/sips", "-g", "pixelWidth", "-g", "pixelHeight", str(percorso)],
            capture_output=True,
            text=True,
            timeout=5,
            check=False,
        )
        mw = re.search(r"pixelWidth:\s*(\d+)", ris.stdout)
        mh = re.search(r"pixelHeight:\s*(\d+)", ris.stdout)
        if mw and mh:
            return int(mw.group(1)), int(mh.group(1))
    except Exception:
        pass
    return None


def comprimi_immagine_leggera(
    percorso_origine: Path,
    destinazione: Path,
    max_lato: int = 1280,
    qualita: int = 84,
) -> Path:
    """Converte e ridimensiona una foto in JPEG leggero (~80-150 KB) evitando file multi-MB inutili su disco."""
    origine = Path(percorso_origine)
    dest = Path(destinazione)
    dest.parent.mkdir(parents=True, exist_ok=True)
    try:
        ris = subprocess.run(
            [
                "/usr/bin/sips",
                "-Z",
                str(max_lato),
                "-s",
                "format",
                "jpeg",
                "-s",
                "formatOptions",
                str(qualita),
                str(origine),
                "--out",
                str(dest),
            ],
            capture_output=True,
            timeout=8,
            check=False,
        )
        if ris.returncode == 0 and dest.exists() and dest.stat().st_size > 1000:
            return dest
    except Exception:
        pass
    if origine.resolve() != dest.resolve():
        shutil.copy2(origine, dest)
    return dest


def ritaglia_foto_prodotto(
    percorso_origine: Path,
    destinazione: Path,
    e_screenshot_app: Optional[bool] = None,
) -> Optional[Path]:
    """Estrae l'area foto prodotto SOLO dagli screenshot dell'app TikTok Shop (senza tagliare foto 9:16 già pulite)."""
    origine = Path(percorso_origine)
    if not origine.exists():
        return None

    dest = Path(destinazione)
    dest.parent.mkdir(parents=True, exist_ok=True)

    dim = dimensioni_immagine(origine)
    if not dim:
        return comprimi_immagine_leggera(origine, dest)

    w, h = dim
    rapporto = h / max(w, 1)
    # Le foto 9:16 hanno rapporto 1.778; gli screenshot iPhone moderni hanno rapporto >= 1.95 (es. 2.16).
    # Ritaglia SOLO se Gemini conferma che è uno screenshot dell'app, oppure (se non specificato) rapporto >= 1.95.
    da_ritagliare = bool(e_screenshot_app) if e_screenshot_app is not None else (rapporto >= 1.95)
    if not da_ritagliare or rapporto < 1.55:
        return comprimi_immagine_leggera(origine, dest, max_lato=1280, qualita=86)

    y_top = int(round(h * 0.125))
    lato_h = int(round(h * 0.368))
    lato_w = int(round(w * 0.92))
    x_left = int(round((w - lato_w) / 2))

    try:
        subprocess.run(
            [
                "/usr/bin/sips",
                "-s",
                "format",
                "jpeg",
                "-s",
                "formatOptions",
                "86",
                "--cropOffset",
                str(y_top),
                str(x_left),
                "-c",
                str(lato_h),
                str(lato_w),
                str(origine),
                "--out",
                str(dest),
            ],
            capture_output=True,
            timeout=6,
            check=False,
        )
        if dest.exists() and dest.stat().st_size > 1000:
            return dest
    except Exception:
        pass
    return comprimi_immagine_leggera(origine, dest)
