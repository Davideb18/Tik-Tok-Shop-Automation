"""Ritaglio automatico pulito della foto prodotto dagli screenshot iPhone di TikTok Shop.

Usa l'utility di sistema macOS `/usr/bin/sips` (0 dipendenze Python, esecuzione ~25ms)
per eliminare la barra di stato iOS superiore, i badge "Trova articoli simili" e il pannello
prezzi/commissioni inferiore, consegnando la foto pulita pronta da allegare a Nano Banana 3 / Flow.
"""

from __future__ import annotations

import re
import shutil
import subprocess
from pathlib import Path
from typing import Optional, Tuple

from sistema_tiktok_shop.configurazione import CARTELLA_IMMAGINI_RITAGLIATE, assicura_cartelle


def leggi_dimensioni_immagine(percorso: Path) -> Optional[Tuple[int, int]]:
    """Restituisce (larghezza, altezza) in pixel usando macOS sips."""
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
        m_w = re.search(r"pixelWidth:\s*(\d+)", ris.stdout)
        m_h = re.search(r"pixelHeight:\s*(\d+)", ris.stdout)
        if m_w and m_h:
            return int(m_w.group(1)), int(m_h.group(1))
    except Exception:
        pass
    return None


def estrai_foto_prodotto_pulita(
    percorso_origine: Path,
    slug_destinazione: str,
) -> Optional[Path]:
    """Ritaglia l'area foto prodotto se l'immagine è uno screenshot verticale dell'app TikTok.

    Layout tipico scheda prodotto TikTok Shop iPhone (rapporto H/W ~ 2.16):
    - 0%  .. 10.5% altezza: barra stato iOS + barra ricerca negozio
    - 10.5% .. 52% altezza: quadrato foto prodotto (con pillola 'Trova articoli simili' in basso a sinistra ~49-54%)
    - 52% .. 100% altezza: banner sconto, titolo, commissione e bottoni Acquista

    Ritaglia un quadrato pulito centrato nella zona superiore della foto prodotto (~11.5% .. 48.0% H,
    con leggero margine laterale 4%) così non compaiono né header né pillola 'Trova articoli simili'.
    Se invece l'immagine sorgente è già quadrata/orizzontale (foto già pulita), la copia direttamente.
    """
    assicura_cartelle()
    origine = Path(percorso_origine)
    if not origine.exists():
        return None

    slug_pulito = re.sub(r"[^a-z0-9_-]+", "-", slug_destinazione.lower()).strip("-") or "prodotto"
    destinazione = CARTELLA_IMMAGINI_RITAGLIATE / f"{slug_pulito}_foto_pulita.jpg"

    dim = leggi_dimensioni_immagine(origine)
    if not dim:
        shutil.copy2(origine, destinazione)
        return destinazione

    larghezza, altezza = dim
    rapporto = altezza / max(larghezza, 1)

    # Se non è uno screenshot verticale di smartphone, converti semplicemente in JPEG pulito
    if rapporto < 1.55:
        subprocess.run(
            ["/usr/bin/sips", "-s", "format", "jpeg", str(origine), "--out", str(destinazione)],
            capture_output=True,
            timeout=6,
            check=False,
        )
        return destinazione if destinazione.exists() else None

    # Calcolo box foto prodotto pulita su screenshot iPhone TikTok Shop
    # `sips --cropOffset Y X -c H W` ritaglia da top=Y, left=X includendo il bordo inferiore del prodotto
    # e fermandosi sopra il badge "Trova articoli simili" (~51% altezza).
    y_top = int(round(altezza * 0.125))
    lato_H = int(round(altezza * 0.382))
    lato_W = int(round(larghezza * 0.92))
    x_left = int(round((larghezza - lato_W) / 2))

    try:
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
                str(lato_H),
                str(lato_W),
                str(origine),
                "--out",
                str(destinazione),
            ],
            capture_output=True,
            text=True,
            timeout=6,
            check=False,
        )
        if destinazione.exists() and destinazione.stat().st_size > 1000:
            return destinazione
    except Exception:
        pass

    shutil.copy2(origine, destinazione)
    return destinazione
