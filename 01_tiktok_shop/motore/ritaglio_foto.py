"""Ritaglio foto prodotto pulita da screenshot iPhone TikTok Shop via macOS sips (zero dipendenze)."""

from __future__ import annotations

from pathlib import Path
import re
import shutil
import subprocess
from typing import Optional, Tuple

from .gemini_api import CARTELLA_IMMAGINI, assicura_cartelle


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


def ritaglia_foto_prodotto(percorso_origine: Path, slug: str) -> Optional[Path]:
    """Estrae l'area foto prodotto dallo screenshot verticale iPhone (esclude barra stato iOS e pannello prezzi)."""
    assicura_cartelle()
    origine = Path(percorso_origine)
    if not origine.exists():
        return None

    slug_ok = re.sub(r"[^a-z0-9_-]+", "-", (slug or "prodotto").lower()).strip("-") or "prodotto"
    dest = CARTELLA_IMMAGINI / f"{slug_ok}_foto_pulita.jpg"

    dim = dimensioni_immagine(origine)
    if not dim:
        shutil.copy2(origine, dest)
        return dest

    w, h = dim
    if (h / max(w, 1)) < 1.55:
        subprocess.run(
            ["/usr/bin/sips", "-s", "format", "jpeg", str(origine), "--out", str(dest)],
            capture_output=True,
            timeout=6,
            check=False,
        )
        return dest if dest.exists() else None

    y_top = int(round(h * 0.125))
    lato_h = int(round(h * 0.368))
    lato_w = int(round(w * 0.92))
    x_left = int(round((w - lato_w) / 2))

    subprocess.run(
        [
            "/usr/bin/sips",
            "-s",
            "format",
            "jpeg",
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
    shutil.copy2(origine, dest)
    return dest
