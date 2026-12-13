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
    (r"\bno\s+blurry\s+\w+\b|\bnot\s+blurry\b", "deep across-the-room smartphone focus"),
    (r"\bno\s+extra\s+fingers?\b|\bno\s+deformed\s+hands?\b|\bdo\s+not\s+distort\b", "anatomically natural five-finger grip"),
    (r"\bno\s+cgi\b|\bno\s+plastic\s+look\b|\bno\s+studio\s+lighting\b", "ordinary unedited indoor phone lighting"),
    (r"\bno\s+(?:sudden\s+jumps?|flickering|artifacts?|warping|morphing|glitches?|cuts?|stickers?|badges?)\b", "smooth natural motion"),
    # Elimina i cliché visivi che fanno sembrare le foto generate dall'AI
    (r"\bfairy\s+lights?\b|\bstring\s+lights?\b|\bchristmas\s+lights?\b", "plain plaster wall and radiator"),
    (r"\bopen\s+notebook\b|\bhandwritten\s+notes?\b|\bopen\s+journal\b|\bopen\s+book\b", "closed laptop corner"),
    (r"\bpotted\s+succulent\b|\bsucculent\s+plant\b|\bsmall\s+plant\b", "ordinary phone charging cable"),
    (r"\bsteaming\s+mug\b|\bsteaming\s+cup\b|\bwisps\s+of\s+steam\b", "plain ceramic mug without visible steam"),
    (r"\bshallow\s+depth\s+of\s+field\b|\bcreamy\s+bokeh\b|\bblurred\s+background\b|\bsoftly\s+blurred\b", "deep f/2.4 wide smartphone focus where background furniture stays sharp"),
    (r"\bgolden\s+hour\b|\bwarm\s+cinematic\b", "neutral overcast daytime window light"),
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
    """Forza estetica grezza da scatto casuale iPhone (tutto a fuoco, zero oggetti da set AI) + singola variante reale."""
    p = sanifica_prompt_visivo(prompt_en)
    ancora = (
        f"Casual unposed quick smartphone snapshot of ONLY ONE single physical item matching the attached product reference image "
        f"({descrizione_variante_en or 'identical shape, material, color, and real details'}), "
        f"placed slightly off-center with natural fabric creases in a normal everyday Italian room: "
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
            "NON inserire volti umani. Quando compaiono mani, usa SEMPRE una sola mano femminile giovane e naturale "
            "(20-28 anni, unghie corte curate semplici, MAI mani maschili e MAI due mani appoggiate rigide simmetriche sul tavolo)."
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

REGOLE OBBLIGATORIE PER FOTO CHE SEMBRANO SCATTATE DAVVERO COL TELEFONO (ZERO EFFETTO AI FINTO):
1. VIETATI TUTTI GLI OGGETTI CLICHÉ DA IMMAGINE AI: non mettere MAI lucine natalizie sul tavolo, piantine grasse in vasetto, tazze col fumo/vapore visibile, quaderni o libri aperti (che generano scritte finte!), composizioni centrate da catalogo.
2. IMPONI DIFETTI OTTICI REALI DA TELEFONO:
   - Tutto a fuoco (`deep f/2.4 wide 26mm iPhone focus across the whole room, background radiator/wall/chair clearly sharp rather than blurred bokeh`).
   - Luce normale e imperfetta di stanza italiana (luce grigia invernale da finestra laterale o normale lampadina di casa, niente luce dorata cinematografica!).
   - Inquadratura leggermente decentrata e spontanea presa dall'alto stando seduti o in piedi (`slightly off-center casual phone snap, slight natural downward angle, subtle everyday clutter like a white USB-C cable or closed laptop edge, natural fabric wrinkles and slight compression`).
3. Struttura delle 4 Foto:
   - Slide 1 (Hook Situazione Reale — SENZA prodotto): foto spontanea in prima persona del momento reale del bisogno (es. una mano femminile con manica di felpa appoggiata vicino alla tastiera del portatile in una stanza invernale normale).
   - Slide 2 (L'Oggetto Reale Appoggiato al Volo): UNA SOLA unità dell'oggetto reale ("{variante_en}") buttata in modo naturale non centrato su divano, letto un po' stropicciato o scrivania vera di casa, tutto a fuoco, zero oggetti messi in posa.
   - Slide 3 (Macro Ravvicinata con Mano Femminile che Tocca il Materiale): inquadratura molto ravvicinata dall'alto dove le dita di UNA mano femminile giovane premono leggermente il materiale/superficie dell'oggetto reale per far percepire la consistenza vera.
   - Slide 4 (In Mano in Prima Persona Pronta all'Uso): una mano femminile giovane tiene l'oggetto reale in modo naturale in camera/salotto normale con luce diurna neutra.
4. Prompt visivi in inglese con "Subject: ... Lighting: ... Camera: ... Technical: ..." e ZERO parole negative.
5. SCRITTE ITALIANE VERE DA TIKTOK (NON FRASI DA TELEVENDITA!):
   - VIETATE frasi da pubblicità tipo "Prendi il tuo a un prezzo piccolissimo prima che finisca!" o "Offerta imperdibile!".
   - Scrivi come una ragazza italiana vera di 24 anni su TikTok: tono spontaneo, ironico o pratico, 8-12 parole massimo (es. "io che studiavo col ghiaccio alle dita finché non ho scoperto questo", "pensavo fosse solo carino e invece scalda sul serio in 2 minuti", "ve l'ho lasciato nel carrello arancione qui sotto").
6. Progetta anche `idea_video_particolare` e `video_10_secondi` (1 solo movimento minimo realistico con mano femminile che preme o gira leggermente l'oggetto, tutto a fuoco, luce naturale neutra).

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
  "titolo_post_it": "Titolo corto accattivante per TikTok (max 65 caratteri, ZERO hashtag, diverso dalla caption)",
  "caption_pronta_it": "2 frasi naturali italiane diverse dal titolo",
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

    titolo_post_raw = str(ris.get("titolo_post_it") or "").strip()
    titolo_post = sanifica_testo_tiktok(re.sub(r"#\S+", "", titolo_post_raw)).strip()[:85]
    if not titolo_post:
        titolo_post = (slides_out[0]["testo_sulla_foto_it"] if slides_out else prodotto["nome_prodotto"])[:85]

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
        "titolo_post_it": titolo_post,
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
