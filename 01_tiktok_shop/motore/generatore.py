"""Regista Creativo TikTok Shop Studio v2 (Restyling AI Foto Prodotto + Video 10s + Angolo Particolare).

Il motore creativo rimane identico sia nella modalità 0 EUR (Google Flow) sia con API esterne (Kling/fal.ai):
- Elimina il ricorso alle foto collage sporche dei venditori: isola UNA singola variante fisica reale
  dell'oggetto e genera 4 slide coerenti e pulite in stile iPhone 16 Pro.
- Adatta dinamicamente formato e presenza umana in base al Casting (Solo Mani & Casa vs Avatar Libreria).
- Propone sempre un'Idea Video Particolare anti-massa studiata sul mercato italiano.
"""

from __future__ import annotations

from datetime import date, datetime
import json
from pathlib import Path
import re
from typing import Any, Dict, List, Optional
import uuid

from .catalogo_prodotti import (
    aggiorna_prodotto,
    aggiungi_prodotto_multifoto,
    calcola_punteggio_e_strategia,
    carica_lezioni_conversione,
    ottieni_prodotto,
)
from .gemini_api import (
    CARTELLA_PACCHETTI,
    ErroreGemini,
    assicura_cartelle,
    chiama_gemini_json,
    fase_calendario,
)
from .libreria_avatar import ottieni_avatar, scegli_casting_per_prodotto

SOSTITUZIONI_POSITIVE = [
    (r"\bno\s+text\b|\bno\s+logos?\b|\bno\s+watermarks?\b", "clean unobstructed frame"),
    (r"\bno\s+blurry\s+\w+\b|\bnot\s+blurry\b", "crisp natural optical focus"),
    (r"\bno\s+extra\s+fingers?\b|\bno\s+deformed\s+hands?\b|\bdo\s+not\s+distort\b", "anatomically natural five-finger grip"),
    (r"\bno\s+cgi\b|\bno\s+plastic\s+look\b|\bno\s+studio\s+lighting\b", "authentic unedited smartphone daylight"),
    (r"\bno\s+(?:sudden\s+jumps?|flickering|artifacts?|warping|morphing|glitches?|cuts?|stickers?|badges?)\b", "smooth clean natural presentation"),
]

SOSTITUZIONI_POLICY_IT = [
    (r"\blink\s+in\s+bio\b|\blink\s+nel\s+profilo\b", "nel carrello arancione qui sotto"),
    (r"\bsolo\s+\d+[\.,]?\d*\s*€\s+oggi\b", "in offerta nel carrello arancione"),
    (r"\bper\s+l['’]offerta\s+di\s+benvenuto\b|\bofferta\s+di\s+benvenuto\b", "in offerta nel carrello"),
    (r"\b(?:miracolos[oaie]|cura|guarisce)\b", "comodissimo ogni giorno"),
]


def sanifica_prompt_visivo(testo: str) -> str:
    pulito = (testo or "").strip()
    for pat, sub in SOSTITUZIONI_POSITIVE:
        pulito = re.sub(pat, sub, pulito, flags=re.IGNORECASE)
    return re.sub(r"\s{2,}", " ", pulito).strip()


def sanifica_testo_tiktok(testo: str) -> str:
    pulito = (testo or "").strip()
    for pat, sub in SOSTITUZIONI_POLICY_IT:
        pulito = re.sub(pat, sub, pulito, flags=re.IGNORECASE)
    return pulito


def _blinda_singolo_oggetto_reale(prompt_en: str, descrizione_variante_en: str) -> str:
    """Forza l'ancoraggio alla singola unità fisica reale eliminando bollini e collage del venditore."""
    p = sanifica_prompt_visivo(prompt_en)
    ancora = (
        f"Using ONLY ONE single physical item matching the attached product reference image "
        f"({descrizione_variante_en or 'identical shape, material, color, and real details'}), "
        f"photographed cleanly in a real lived-in Italian room completely free of promotional graphics: "
    )
    if "attached product reference image" not in p.lower() and "attached reference image" not in p.lower():
        if p.startswith("Subject:"):
            p = "Subject: " + ancora + p[len("Subject:") :].lstrip()
        else:
            p = "Subject: " + ancora + p
    return p


def genera_piano_studio(
    id_prodotto: str,
    id_avatar_forzato: str = "",
    angolo_utente: str = "",
    data_rif: Optional[date] = None,
) -> Dict[str, Any]:
    """Crea il piano creativo completo (Strategia + Idea Particolare + 4 Foto Rifatte + Video 10s + Testi)."""
    assicura_cartelle()
    prodotto = ottieni_prodotto(id_prodotto)
    if not prodotto:
        raise ValueError("Prodotto non trovato nel catalogo.")

    contesto = fase_calendario(data_rif)
    casting = scegli_casting_per_prodotto(prodotto)
    avatar = ottieni_avatar(id_avatar_forzato) if id_avatar_forzato else None
    if not avatar:
        avatar = casting["avatar_scelto"]

    usa_persona = avatar.get("id_avatar") != "pov_mani_casa"
    variante_en = prodotto.get("variante_singola_bloccata_en") or (
        f"the exact single {prodotto['nome_prodotto']} item shown in the reference photo"
    )
    lezioni = carica_lezioni_conversione()[-4:]

    prezzo_rif = prodotto.get("prezzo_reale_eur")
    fascia_testo = (
        f"sotto i {((int(prezzo_rif) // 5) + 1) * 5} euro"
        if (prezzo_rif and prezzo_rif >= 8)
        else "a un prezzo piccolissimo"
    )

    istruzione_stile = (
        f"Usa la persona salvata '{avatar['nome']}': {avatar['descrizione_visiva_en']}. "
        "L'utente allegherà sia la Foto Prodotto sia la Foto Avatar."
        if usa_persona
        else (
            "NON inserire volti umani: usa solo inquadrature in prima persona (POV) con mani naturali curate "
            "e l'oggetto ambientato su scrivania, comodino, divano o tavolo di una vera casa italiana luminosa."
        )
    )

    immagini_contesto: List[Path] = []
    if prodotto.get("percorso_foto_riferimento") and Path(prodotto["percorso_foto_riferimento"]).exists():
        immagini_contesto.append(Path(prodotto["percorso_foto_riferimento"]))

    prompt = f"""Sei il direttore creativo di uno studio TikTok Shop Italia ad alte conversioni.
Progetta il contenuto completo per vendere questo prodotto sul mercato italiano:
- Prodotto: {prodotto['nome_prodotto']} (Categoria: {prodotto['categoria']})
- Tipo dimostrazione: {prodotto['tipo_dimostrazione']} | Formato consigliato: {prodotto['etichetta_formato']}
- Fascia prezzo sicura da citare nei testi (mai centesimi fissi): "{fascia_testo}" | Consegna: {prodotto['finestra_consegna']}
- Data e stagione: {contesto['data_iso']} ({contesto['titolo']}). {contesto['istruzione']}
- Singola variante fisica bloccata (da isolare eliminando eventuali bollini/collage della foto venditore): "{variante_en}"
- Stile visivo scelto: {istruzione_stile}
- Richiesta extra utente: "{angolo_utente or 'massima semplicità e conversione'}"
{f"- Lezioni apprese dai video precedenti del profilo: {lezioni}" if lezioni else ""}

REGOLE OBBLIGATORIE:
1. Niente foto grezze del venditore: progetta 4 Slide fotografiche coerenti rifatte con AI stile vero iPhone 16 Pro:
   - Slide 1 (Hook Problema/Situazione — SENZA prodotto): mostra solo il momento quotidiano riconoscibile in cui nasce il bisogno (es. mani fredde alla scrivania, disordine trucco, preparazione regalo), così ferma lo scroll e non inventa oggetti.
   - Slide 2 (L'Oggetto Reale Ambientato): mostra UNA SOLA unità dell'oggetto reale ("{variante_en}") nel suo ambiente d'uso naturale in casa italiana, ripulito da ogni scritta pubblicitaria o bollino del venditore.
   - Slide 3 (Dettaglio Ravvicinato Qualità): primo piano nitido da iPhone tenuto in mano o appoggiato che esalta morbidezza, materiale o funzione pratica dell'oggetto reale.
   - Slide 4 (Chiusura Desiderio / Idea Regalo + Carrello): inquadratura finale accogliente dell'oggetto reale con invito naturale al carrello arancione.
2. Tutti i prompt visivi devono essere in inglese con struttura "Subject: ... Lighting: ... Camera: ... Technical: ..." e ZERO parole negative (vietato usare 'no text', 'no blurry', 'no stickers', 'no extra fingers').
3. I testi italiani da stampare sulle 4 slide devono essere brevissimi (massimo 10-13 parole, colloquiali, grandi e immediati da leggere su smartphone).
4. Progetta anche `idea_video_particolare`: un format video originale di 9-10 secondi (diverso dalla solita televendita) che sta funzionando su TikTok per questo genere di oggetto, più il prompt Video 10s con 1 solo movimento semplice e realistico (compatibile sia con Google Flow sia con Kling 3.0).

Restituisci ESCLUSIVAMENTE questo JSON valido:
{{
  "strategia_in_breve": "2 frasi chiare in italiano su come vendere questo prodotto senza sembrare una pubblicità",
  "idea_video_particolare": {{
    "titolo_format": "es. 'POV: 9 di mattina alla scrivania gelata vs 10 secondi dopo'",
    "perche_spacca": "1 frase sul perché trattiene le persone fino alla fine",
    "come_funziona_in_3_passi": ["Passo 1...", "Passo 2...", "Passo 3..."]
  }},
  "carosello_4_slide": [
    {{
      "numero": 1,
      "titolo_slide": "1. Cattura l'Attenzione (Il Problema)",
      "mostra_prodotto": false,
      "prompt_inglese": "Subject: ... Lighting: ... Camera: ... Technical: ...",
      "testo_sulla_foto_it": "max 12 parole d'impatto"
    }},
    {{
      "numero": 2,
      "titolo_slide": "2. Il Prodotto in Casa Vera (Foto Rifatta Pulita)",
      "mostra_prodotto": true,
      "prompt_inglese": "Subject: ... Lighting: ... Camera: ... Technical: ...",
      "testo_sulla_foto_it": "max 12 parole sul beneficio immediato"
    }},
    {{
      "numero": 3,
      "titolo_slide": "3. Dettaglio Da Vicino (Qualità e Materiale)",
      "mostra_prodotto": true,
      "prompt_inglese": "Subject: ... Lighting: ... Camera: ... Technical: ...",
      "testo_sulla_foto_it": "max 12 parole su qualità/comodità"
    }},
    {{
      "numero": 4,
      "titolo_slide": "4. Valore e Invito al Carrello",
      "mostra_prodotto": true,
      "prompt_inglese": "Subject: ... Lighting: ... Camera: ... Technical: ...",
      "testo_sulla_foto_it": "max 12 parole con invito al carrello qui sotto"
    }}
  ],
  "video_10_secondi": {{
    "prompt_foto_iniziale": "Subject: ... Lighting: ... Camera: ... Technical: ...",
    "prompt_movimento_10s": "Subject: Generate a single continuous 10-second vertical 9:16 smartphone video starting from the attached frame... Lighting: ... Camera: ... Technical: ...",
    "testo_0_4s": "frase hook iniziale breve",
    "testo_5_10s": "frase finale + carrello arancione"
  }},
  "caption_pronta_it": "2 frasi naturali italiane",
  "hashtag_italia": ["#tiktokshopitalia", "#consigliutili", "#ideeregalo", "#casaitalia", "#scopertetiktok"]
}}"""

    ris, meta = chiama_gemini_json(
        prompt=prompt,
        percorsi_immagini=immagini_contesto or None,
        temperatura=0.28,
        timeout_sec=45,
    )

    slides_out: List[Dict[str, Any]] = []
    for idx, sl in enumerate((ris.get("carosello_4_slide") or [])[:4], 1):
        if not isinstance(sl, dict):
            continue
        mostra_prod = idx > 1 or bool(sl.get("mostra_prodotto"))
        if idx == 1:
            mostra_prod = False

        allegati: List[str] = []
        if mostra_prod:
            allegati.append("Allega Foto Prodotto")
        if usa_persona and idx in (1, 2, 4):
            allegati.append(f"Allega Foto Avatar ({avatar['nome']})")
        if not allegati:
            allegati.append("Nessuna foto da allegare")

        p_raw = str(sl.get("prompt_inglese") or "")
        p_clean = _blinda_singolo_oggetto_reale(p_raw, variante_en) if mostra_prod else sanifica_prompt_visivo(p_raw)

        slides_out.append(
            {
                "numero": idx,
                "titolo_slide": str(sl.get("titolo_slide") or f"Slide {idx}"),
                "mostra_prodotto": mostra_prod,
                "allegati_richiesti": allegati,
                "prompt_inglese": p_clean,
                "testo_sulla_foto_it": sanifica_testo_tiktok(str(sl.get("testo_sulla_foto_it") or "")),
            }
        )

    vid_in = ris.get("video_10_secondi") or {}
    allegati_v1 = ["Allega Foto Prodotto"] + ([f"Allega Foto Avatar ({avatar['nome']})"] if usa_persona else [])
    video_out = {
        "allegati_passo_1": allegati_v1,
        "prompt_foto_iniziale": _blinda_singolo_oggetto_reale(str(vid_in.get("prompt_foto_iniziale") or ""), variante_en),
        "allegati_passo_2": ["Allega la Foto generata al Passo 1 (oppure la Slide 2 del carosello)"],
        "prompt_movimento_10s": _blinda_singolo_oggetto_reale(str(vid_in.get("prompt_movimento_10s") or ""), variante_en),
        "testo_0_4s": sanifica_testo_tiktok(str(vid_in.get("testo_0_4s") or "")),
        "testo_5_10s": sanifica_testo_tiktok(str(vid_in.get("testo_5_10s") or "")),
    }

    hashtag = [
        h if str(h).startswith("#") else f"#{h}"
        for h in (ris.get("hashtag_italia") or ["#tiktokshopitalia", "#scopertetiktok"])[:6]
    ]

    idea_raw = ris.get("idea_video_particolare") or {}
    idea_out = {
        "titolo_format": str(idea_raw.get("titolo_format") or "Dimostrazione Rapida Prima e Dopo"),
        "perche_spacca": str(idea_raw.get("perche_spacca") or "Mostra subito la differenza pratica nei primi 2 secondi."),
        "come_funziona_in_3_passi": [str(x) for x in (idea_raw.get("come_funziona_in_3_passi") or [])[:4]],
    }

    piano = {
        "id_piano": "plan_" + uuid.uuid4().hex[:8],
        "generato_il": datetime.now().isoformat(timespec="seconds"),
        "modello_usato": meta.get("modello_usato", ""),
        "durata_sec": meta.get("durata_sec", 0),
        "avatar_applicato": {
            "id_avatar": avatar["id_avatar"],
            "nome": avatar["nome"],
            "percorso_foto": avatar.get("percorso_foto", ""),
        },
        "motivo_casting": casting["motivo_scelta"],
        "strategia_in_breve": str(ris.get("strategia_in_breve") or ""),
        "idea_video_particolare": idea_out,
        "carosello_4_slide": slides_out,
        "video_10_secondi": video_out,
        "caption_pronta_it": sanifica_testo_tiktok(str(ris.get("caption_pronta_it") or "")),
        "hashtag_italia": hashtag,
    }

    # Salva sia nel record prodotto sia come file leggibile in pacchetti_pronti/
    percorso_md = CARTELLA_PACCHETTI / f"{(data_rif or date.today()).isoformat()}_{prodotto['slug']}.md"
    percorso_json = CARTELLA_PACCHETTI / f"{(data_rif or date.today()).isoformat()}_{prodotto['slug']}.json"
    piano["percorso_markdown"] = str(percorso_md)
    percorso_md.write_text(_formatta_md_studio(prodotto, piano), encoding="utf-8")
    percorso_json.write_text(json.dumps({"prodotto": prodotto, "piano": piano}, indent=2, ensure_ascii=False), encoding="utf-8")

    aggiorna_prodotto(id_prodotto, {"piano_creativo": piano})
    return piano


def _formatta_md_studio(prodotto: Dict[str, Any], piano: Dict[str, Any]) -> str:
    righe = [
        f"# {prodotto['nome_prodotto']} (Punteggio {prodotto['punteggio_profitto']}/100)",
        "",
        f"- **Verdetto**: {prodotto['verdetto_breve']}",
        f"- **Stile Visivo**: {piano['avatar_applicato']['nome']} — {piano['motivo_casting']}",
        f"- **Strategia**: {piano['strategia_in_breve']}",
        "",
        f"## Idea Video Particolare: {piano['idea_video_particolare']['titolo_format']}",
        f"- {piano['idea_video_particolare']['perche_spacca']}",
        *[f"- {p}" for p in piano["idea_video_particolare"]["come_funziona_in_3_passi"]],
        "",
        "## Carosello 4 Foto Rifatte Pulite (Nano Banana 3)",
        "",
    ]
    for sl in piano["carosello_4_slide"]:
        righe.extend(
            [
                f"### {sl['titolo_slide']}",
                f"- **Cosa allegare**: {', '.join(sl['allegati_richiesti'])}",
                f"- **Scritta sulla foto**: {sl['testo_sulla_foto_it']}",
                "```text",
                sl["prompt_inglese"],
                "```",
                "",
            ]
        )
    v = piano["video_10_secondi"]
    righe.extend(
        [
            "## Video Breve 10 Secondi (Google Flow / Kling)",
            f"- **Passo 1 Allegati**: {', '.join(v['allegati_passo_1'])}",
            "```text",
            v["prompt_foto_iniziale"],
            "```",
            f"- **Passo 2 Allegati**: {', '.join(v['allegati_passo_2'])}",
            "```text",
            v["prompt_movimento_10s"],
            "```",
            f"- **Scritta 0-4s**: {v['testo_0_4s']}",
            f"- **Scritta 5-10s**: {v['testo_5_10s']}",
            "",
            "## Descrizione Post (Caption + Hashtag)",
            "```text",
            f"{piano['caption_pronta_it']}\n{' '.join(piano['hashtag_italia'])}",
            "```",
        ]
    )
    return "\n".join(righe)


# ---------------------------------------------------------------------------
# Wrapper compatibili per comandi CLI diretti
# ---------------------------------------------------------------------------

def analizza_screenshot_rapido_cli(percorso: Path, genera_subito: bool = True) -> Dict[str, Any]:
    prod = aggiungi_prodotto_multifoto([percorso])
    piano = None
    if genera_subito and prod.get("semaforo") != "ROSSO":
        piano = genera_piano_studio(prod["id_prodotto"])
    return {"prodotto": ottieni_prodotto(prod["id_prodotto"]), "piano": piano}
