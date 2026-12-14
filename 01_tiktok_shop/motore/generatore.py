"""Regista Creativo TikTok Shop Studio v2 (Restyling AI Foto Prodotto + Video 10s + Angolo Particolare).

Il motore creativo rimane identico sia nella modalità 0 EUR (Google Flow) sia con API esterne (Kling/fal.ai):
- Elimina il ricorso alle foto collage sporche dei venditori: isola UNA singola variante fisica reale
  dell'oggetto e genera 4 slide coerenti e pulite in stile iPhone 16 Pro.
- Adatta dinamicamente formato e presenza umana in base al Casting (Solo Mani & Casa vs Avatar Libreria).
- Propone sempre un'Idea Video Particolare anti-massa studiata sul mercato italiano.
"""

from __future__ import annotations

from datetime import date, datetime
from pathlib import Path
import re
from typing import Any, Dict, List, Optional
import uuid

from .catalogo_prodotti import (
    aggiorna_prodotto,
    carica_lezioni_conversione,
    ottieni_prodotto,
)
from .gemini_api import (
    assicura_cartelle,
    chiama_gemini_json,
    fase_calendario,
)
from .libreria_avatar import ottieni_avatar, scegli_casting_per_prodotto

SOSTITUZIONI_POSITIVE = [
    (r"\bno\s+text\b|\bno\s+logos?\b|\bno\s+watermarks?\b", "clean unobstructed frame"),
    (r"\bno\s+blurry\s+\w+\b|\bnot\s+blurry\b", "deep across-the-room smartphone focus"),
    (r"\bno\s+extra\s+fingers?\b|\bno\s+deformed\s+hands?\b|\bdo\s+not\s+distort\b", "anatomically natural five-finger grip"),
    (r"\bno\s+cgi\b|\bno\s+plastic\s+look\b|\bno\s+studio\s+lighting\b|\bno\s+artificial\s+\w+\b|\bno\s+filters?\b", "ordinary unedited indoor phone lighting"),
    (r"\bzero\s+staged\s+props\b", "authentic everyday lived-in room"),
    (r"\bzero\s+blur\b", "crisp sharp detail throughout"),
    (r"\bno\s+(?:sudden\s+jumps?|flickering|artifacts?|warping|morphing|glitches?|cuts?|stickers?|badges?)\b", "smooth natural motion"),
    # Elimina i cliché visivi che fanno sembrare le foto generate dall'AI
    (r"\bfairy\s+lights?\b|\bstring\s+lights?\b|\bchristmas\s+lights?\b", "plain plaster wall and radiator"),
    (r"\bopen\s+notebook\b|\bhandwritten\s+notes?\b|\bopen\s+journal\b|\bopen\s+book\b", "closed laptop edge"),
    (r"\bpotted\s+succulent\b|\bsucculent\s+plant\b|\bsmall\s+plant\b", "ordinary phone charging cable"),
    (r"\bsteaming\s+mug\b|\bsteaming\s+cup\b|\bwisps\s+of\s+steam\b", "plain ceramic mug"),
    (r"\brather\s+than\s+blurred\s+bokeh\b|\bshallow\s+depth\s+of\s+field\b|\bcreamy\s+bokeh\b|\bblurred\s+background\b|\bsoftly\s+blurred\b", "deep f/2.4 wide smartphone focus with background wall and furniture completely in sharp focus"),
    (r"\bclosed\s+laptop\s+keyboard\b", "open laptop keyboard"),
    (r"\bgolden\s+hour\b|\bwarm\s+cinematic\b", "neutral overcast daytime window light"),
]

SOSTITUZIONI_POLICY_IT = [
    (r"\blink\s+in\s+bio\b|\blink\s+nel\s+profilo\b", "nel carrello arancione qui sotto"),
    (r"\bsolo\s+\d+[\.,]?\d*\s*€\s+oggi\b", "in offerta nel carrello arancione"),
    (r"\bper\s+l['’]offerta\s+di\s+benvenuto\b|\bofferta\s+di\s+benvenuto\b", "in offerta nel carrello"),
    (r"\ba\s+un\s+prezzo\s+piccolissimo\b|\bprezzo\s+piccolissimo\b", "a meno di 10 euro"),
    (r"\btrovate\s+tutto\s+nel\s+carrello\b", "ve l'ho lasciato nel carrello"),
    (r"\bordina\s+adesso\b|\bacquista\s+ora\b", "lo trovi qui sotto"),
    (r"\bmai\s+pi[ùu]\s+senza\b", "ormai lo uso ogni giorno"),
    (r"\bgiornate\s+gelide\b", "quando fa freddo in casa"),
    (r"\bofferta\s+imperdibile\b|\bla\s+svolta\s+perfetta\b|\bcoccola\s+garantita\b", "vale molto più di quanto costa"),
    (r"\b(?:miracolos[oaie]|cura|guarisce)\b", "comodissimo ogni giorno"),
]

ARCHETIPI_HOOK: Dict[str, str] = {
    "AUTO": "Scegli l'angolo psicologico ad altissima ritenzione più forte per questo oggetto (POV problema reale, scettica ricreduta oppure anti-spreco sotto budget).",
    "POV_PROBLEMA": "Angolo POV Problema Quotidiano: Slide 1 mostra il momento esatto del fastidio reale senza il prodotto e chiude con loop aperto (->) che obbliga a scorrere alla Slide 2.",
    "SCETTICA_RICREDUTA": "Angolo Scettica -> Ricreduta: Slide 1 parte con scetticismo sincero ('pensavo fosse la solita cavolata vista su TikTok finché non l'ho provato ->') e Slide 2-3 mostrano perché funziona davvero.",
    "SOTTO_BUDGET": "Angolo Anti-Spreco / Sotto Budget: Slide 1 mette a contrasto quanto si spende di solito per risolvere questo problema vs la scoperta economica (->), Slide 2-4 mostrano valore reale.",
    "REGALO_FURBO": "Angolo Idea Regalo / Auto-Regalo Furbo: Slide 1 cattura chi cerca un regalo che sembri costoso spendendo poco (->), Slide 2-4 mostrano l'effetto dal vivo.",
}


def sanifica_prompt_visivo(testo: str) -> str:
    pulito = (testo or "").strip()
    for pat, sub in SOSTITUZIONI_POSITIVE:
        pulito = re.sub(pat, sub, pulito, flags=re.IGNORECASE)
    return re.sub(r"\s{2,}", " ", pulito).strip()


def _forza_solo_mano_pov(prompt_en: str) -> str:
    """In modalità senza volto, impedisce che Gemini generi ritratti frontali o persone intere."""
    p = re.sub(
        r"\b(?:front-facing\s+phone\s+snap|selfie\s+camera\s+angle|selfie\s+portrait)\b",
        "rear smartphone first-person POV shot framed strictly from wrist to fingers",
        prompt_en,
        flags=re.IGNORECASE,
    )
    p = re.sub(
        r"\b(?:A\s+single\s+young\s+woman|A\s+young\s+woman)\s+holding\b",
        "First-person POV framed strictly from wrist to fingers of one young woman's hand holding",
        p,
        flags=re.IGNORECASE,
    )
    return p


def sanifica_testo_tiktok(testo: str) -> str:
    pulito = (testo or "").strip()
    for pat, sub in SOSTITUZIONI_POLICY_IT:
        pulito = re.sub(pat, sub, pulito, flags=re.IGNORECASE)
    return pulito


def _blinda_singolo_oggetto_reale(prompt_en: str, descrizione_variante_en: str) -> str:
    """Forza estetica grezza da scatto casuale iPhone (tutto a fuoco, zero oggetti da set AI) + singola variante reale senza duplicazioni."""
    p = sanifica_prompt_visivo(prompt_en)
    if "attached product reference image" not in p.lower() and "attached reference image" not in p.lower():
        corpo = p[len("Subject:") :].lstrip() if p.startswith("Subject:") else p
        # Evita di ripetere due volte la stessa descrizione fisica se già presente nel prompt
        var_clean = (descrizione_variante_en or "").strip()
        gia_descritta = bool(var_clean) and var_clean[:35].lower() in corpo.lower()
        nota_var = "" if gia_descritta else f" ({var_clean or 'identical shape, material, color, and real details'})"
        ancora = (
            f"Casual unposed quick smartphone snapshot of ONLY ONE single physical item matching the attached product reference image"
            f"{nota_var}, placed slightly off-center with natural creases in a normal everyday Italian room: "
        )
        p = "Subject: " + ancora + corpo
    return p


def _blinda_video_ugc(prompt_en: str, mostra_prodotto: bool = True, e_estensione: bool = False) -> str:
    """Garantisce prompt video UGC energico per Google Flow (Omni 1.2) con voce italiana nativa e continuità Extend."""
    p = sanifica_prompt_visivo(prompt_en)
    p = re.sub(r"\bcasual\s+unposed\s+quick\s+smartphone\s+snapshot\b", "energetic handheld vertical 9:16 smartphone UGC video", p, flags=re.IGNORECASE)
    p = re.sub(r"\bno\s+(?:subtitles?|captions?|background\s+music|music|text\s+overlays?)\b", "clean unobstructed frame with natural spoken voice only", p, flags=re.IGNORECASE)
    p = re.sub(r"\bwith\s+(?:subtitles?|captions?)\s+on\s+screen\b", "clean unobstructed video frame", p, flags=re.IGNORECASE)
    if e_estensione:
        if "continuing seamlessly" not in p.lower() and "continue seamlessly" not in p.lower():
            corpo = p[len("Subject:") :].lstrip() if p.startswith("Subject:") else p
            p = (
                "Continuing seamlessly from the previous clip with the exact same woman, same Italian voice cadence, "
                "same outfit and room lighting: " + corpo
            )
    elif mostra_prodotto and "attached" not in p.lower() and "ingredient" not in p.lower():
        corpo = p[len("Subject:") :].lstrip() if p.startswith("Subject:") else p
        p = (
            "Handheld vertical 9:16 smartphone UGC video using the exact single physical product from the attached ingredient image: "
            + corpo
        )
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
    if prezzo_rif is None:
        fascia_testo = "costa pochissimo"
    elif prezzo_rif < 10:
        fascia_testo = "costa meno di 10 euro"
    else:
        fascia_testo = f"sotto i {((int(prezzo_rif) // 5) + 1) * 5} euro"

    istruzione_stile = (
        f"Usa la persona salvata '{avatar['nome']}': {avatar['descrizione_visiva_en']}. "
        "L'utente allegherà sia la Foto Prodotto sia la Foto Avatar."
        if usa_persona
        else (
            "NON inserire volti umani. Quando compaiono mani, usa SEMPRE una sola mano femminile giovane e naturale "
            "(20-28 anni, unghie corte curate semplici, MAI mani maschili e MAI due mani appoggiate rigide simmetriche sul tavolo)."
        )
    )

    creator_video_en = (
        avatar["descrizione_visiva_en"]
        if usa_persona
        else (
            "a natural relatable 24-year-old Italian woman with shoulder-length wavy brown hair loosely clipped back, "
            "wearing an everyday cozy knit sweater, authentic unretouched skin texture, lively warm facial expressions"
        )
    )

    immagini_contesto: List[Path] = []
    if prodotto.get("percorso_foto_riferimento") and Path(prodotto["percorso_foto_riferimento"]).exists():
        immagini_contesto.append(Path(prodotto["percorso_foto_riferimento"]))

    istruzione_angolo = ARCHETIPI_HOOK.get((angolo_utente or "").strip().upper(), angolo_utente or ARCHETIPI_HOOK["AUTO"])
    prompt = f"""Sei il direttore creativo di uno studio TikTok Shop Italia ad alte conversioni (specializzato in Video UGC parlati ad alta ritenzione su Google Flow Omni 1.2 + Caroselli foto realistici).
Progetta il contenuto completo per vendere questo prodotto sul mercato italiano:
- Prodotto: {prodotto['nome_prodotto']} (Categoria: {prodotto['categoria']})
- Tipo dimostrazione: {prodotto['tipo_dimostrazione']} | Formato consigliato: {prodotto['etichetta_formato']}
- Fascia prezzo sicura da citare nei testi (mai centesimi fissi): "{fascia_testo}" | Consegna: {prodotto['finestra_consegna']}
- Data e stagione: {contesto['data_iso']} ({contesto['titolo']}). {contesto['istruzione']}
- Singola variante fisica bloccata (SOLO oggetto isolato): "{variante_en}"
- Stile visivo per le 4 FOTO Carosello: {istruzione_stile}
- Creator UGC protagonista del VIDEO (con viso, gestualità energica e VOCE ITALIANA parlata in camera): {creator_video_en}
- Archetipo Hook / Angolo da usare: {istruzione_angolo}
{f"- Lezioni apprese dai video precedenti del profilo: {lezioni}" if lezioni else ""}

REGOLE OBBLIGATORIE PER LE 4 FOTO CAROSELLO (STILE TELEFONO VERO, ZERO EFFETTO AI):
1. VIETATI TUTTI GLI OGGETTI CLICHÉ DA IMMAGINE AI: mai lucine natalizie sul tavolo, piantine grasse in vasetto, tazze col vapore visibile, quaderni/libri aperti, composizioni centrate da catalogo.
2. OTTICA REALE DA TELEFONO (SOLO PAROLE POSITIVE, MAI SCRIVERE "bokeh" O "blur"):
   - Tutto a fuoco (`deep f/2.4 wide 26mm iPhone focus across the whole room, background radiator, plaster wall and chair completely in sharp focus`).
   - Luce normale e imperfetta di stanza italiana, inquadratura leggermente decentrata (`slightly off-center casual phone snap, subtle everyday clutter like a white USB-C cable, natural fabric wrinkles, subtle phone sensor grain`).
3. Struttura delle 4 Foto:
   - Slide 1 (Hook Situazione Reale — SENZA prodotto): momento reale del bisogno in stanza italiana normale.
   - Slide 2 (Prodotto in Casa Vera): UNA SOLA unità dell'oggetto ("{variante_en}") appoggiata in modo naturale non centrato, tutto a fuoco.
   - Slide 3 (Macro Ravvicinata con Mano Femminile): dita di UNA mano femminile giovane premono leggermente il materiale/superficie.
   - Slide 4 (In Mano in Prima Persona POV — zero volti se Solo Mani): dal polso alle dita di una mano femminile che tiene l'oggetto.
4. SCRITTE ITALIANE VERE DA TIKTOK (ZERO TELEVENDITA, ZERO PROMESSE CONSEGNA FALSE!):
   - ESPRESSIONI VIETATE: "prezzo piccolissimo", "mai più senza", "giornate gelide", "trovate tutto", "ordina adesso", "acquista ora", "offerta imperdibile", "la svolta perfetta", "coccola garantita", "consegna rapida".
   - Tono da ragazza italiana reale di 23-26 anni che parla a un'amica (8-12 parole max per slide).
   - Slide 1 DEVE avere un **loop aperto** (`->`) che obbliga lo swipe a Slide 2.

REGOLE OBBLIGATORIE PER IL VIDEO UGC VIRALE CONTINUO PARLATO IN ITALIANO (GOOGLE FLOW — OMNI 1.2 FLASH + EXTEND):
- VIETATI VIDEO LENTI, SILENZIOSI O CLIP STACCATE CHE CAMBIANO FACCIA/VOCE!
- Usa il flusso **CONTINUO CON `EXTEND` (ESTENDI)** di Google Flow (`Scene Builder`): **1 Clip Base + 2 Estensioni continue** = 1 unico video fluido da 12-16s dove faccia, voce italiana, maglione e stanza restano IDENTICI AL 100% senza stacchi finti!
  * **Passo 1 — Clip Base (0-5s, allega Foto Prodotto in `Video -> Ingredients`)**: inquadratura selfie a braccio teso in ambiente italiano reale (scrivania col PC, macchina fredda, divano o specchio). La creator parte già a metà reazione con il prodotto già visibile appoggiato vicino a lei (o mentre lo afferra sul finale!), guarda dritta in camera con energia e **parla velocemente in italiano colloquiale naturale** con un hook che blocca lo scroll (12-16 parole).
  * **Passo 2 — `+ Extend 1` (5-10s — Utilizzo Reale al 100%, ZERO stacco finto!)**: NON ricrea una scena nuova da zero — **continua dal fotogramma e dalla voce esatta del Passo 1** (`Continuing seamlessly from the previous clip with the exact same woman, same Italian voice, same sweater and room lighting...`). Ora la creator **USA DAVVERO l'oggetto fisico** (es. infila entrambe le mani nello scaldamani e sorride di sollievo, o usa la spazzola) continuando a parlare energicamente in italiano (13-18 parole).
  * **Passo 3 — `+ Extend 2` (10-15s — Dettaglio Vicino + Carrello, continuità totale!)**: continua dal fotogramma esatto del Passo 2 (`Continuing seamlessly...`), avvicina l'oggetto all'obiettivo del telefono per far vedere consistenza/dettagli reali e chiude parlando in italiano con fascia prezzo sicura ("{fascia_testo}") e invito al carrello arancione (11-15 parole).
- Più **1 Prompt Unico Rapido da 8-12s** (tutto in 1 sola generazione per test istantaneo senza neanche fare Extend).
- SINTASSI OBBLIGATORIA OMNI 1.2 (AUDIO ITALIANO NATIVO):
  1. Clip Base inizia con: `Handheld vertical 9:16 smartphone UGC selfie video, arm's-length framing with organic energetic micro-movements.` + descrizione creator (`{creator_video_en}`) + prodotto dall'ingredient allegato (`the exact single product from the attached ingredient image`) + azione fisica concreta in inglese (MAI generico "using the product"!).
  2. Extend 1 e Extend 2 iniziano SEMPRE con: `Continuing seamlessly from the previous clip with the exact same woman, same Italian voice, same outfit and room lighting,` + azione fisica concreta continua!
  3. Inserisci SEMPRE il dialogo parlato esatto in italiano parlato naturale e grammaticalmente perfetto (rileggi ad alta voce: soggetto coerente, frasi brevi di 10-14 parole come parla davvero una ragazza di 23 anni su TikTok, MAI costruzioni contorte o cambi di soggetto a metà frase!) tra virgolette: `speaking quickly and enthusiastically in natural colloquial Italian: "..."`
  4. Chiudi SEMPRE con: `Audio: clear close-up smartphone microphone voice recording keeping the exact same Italian voice and natural room acoustics, energetic fast pacing, clean unobstructed frame.` (MAI chiedere sottotitoli sullo schermo!).

Restituisci ESCLUSIVAMENTE questo JSON valido:
{{
  "strategia_in_breve": "2 frasi chiare in italiano su angolo psicologico e ritmo del video UGC",
  "idea_video_particolare": {{
    "titolo_format": "titolo breve, energico e specifico per questo prodotto",
    "perche_spacca": "1 frase sul perché l'hook trattiene chi scrolla nei primi 2 secondi",
    "come_funziona_in_3_passi": ["Clip 1 (0-4s): ...", "Clip 2 (4-9s): ...", "Clip 3 (9-14s): ..."]
  }},
  "carosello_4_slide": [
    {{
      "numero": 1,
      "titolo_slide": "1. Cattura l'Attenzione (Il Problema)",
      "mostra_prodotto": false,
      "prompt_inglese": "Subject: ... Lighting: ... Camera: ... Technical: ...",
      "testo_sulla_foto_it": "max 12 parole con loop aperto ->"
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
      "testo_sulla_foto_it": "max 12 parole su qualità/consistenza"
    }},
    {{
      "numero": 4,
      "titolo_slide": "4. Valore e Invito al Carrello",
      "mostra_prodotto": true,
      "prompt_inglese": "Subject: ... Lighting: ... Camera: ... Technical: ...",
      "testo_sulla_foto_it": "max 12 parole con invito al carrello arancione"
    }}
  ],
  "video_ugc_virale": {{
    "ambientazione_it": "es. 'Alla scrivania col portatile in una mattina fredda' oppure 'In macchina prima di partire'",
    "clip_3_scene": [
      {{
        "numero": 1,
        "titolo_clip": "1. Clip Base (0–5s) — Hook & Prodotto in Scena",
        "durata_sec": "4-5s",
        "mostra_prodotto": true,
        "azione_it": "cosa fa fisicamente la creator con il prodotto già vicino in scena",
        "battuta_parlata_it": "battuta energica parlata in italiano naturale (12-16 parole)",
        "prompt_google_flow_en": "Handheld vertical 9:16 smartphone UGC selfie video using the exact single product from the attached ingredient image... speaking quickly in natural colloquial Italian: \"...\" Audio: ..."
      }},
      {{
        "numero": 2,
        "titolo_clip": "2. + Extend 1 (5–10s) — Utilizzo Reale Continuo",
        "durata_sec": "+5s Extend",
        "mostra_prodotto": true,
        "azione_it": "continua dalla clip 1 usando concretamente il prodotto",
        "battuta_parlata_it": "battuta parlata continua mentre lo usa davvero (13-18 parole)",
        "prompt_google_flow_en": "Continuing seamlessly from the previous clip with the exact same woman, same Italian voice, same outfit and room lighting... speaking energetically in natural colloquial Italian: \"...\" Audio: ..."
      }},
      {{
        "numero": 3,
        "titolo_clip": "3. + Extend 2 (10–15s) — Dettaglio Vicino + Carrello",
        "durata_sec": "+5s Extend",
        "mostra_prodotto": true,
        "azione_it": "continua dalla clip 2 avvicinando l'oggetto alla lente e chiudendo",
        "battuta_parlata_it": "battuta finale continua con fascia prezzo e carrello arancione (11-15 parole)",
        "prompt_google_flow_en": "Continuing seamlessly from the previous clip with the exact same woman, same Italian voice, same outfit and room lighting... speaking enthusiastically in natural colloquial Italian: \"...\" Audio: ..."
      }}
    ],
    "prompt_unico_veloce_10s_en": "Handheld vertical 9:16 smartphone UGC selfie video (8-10s fast single shot) using the exact single product from the attached ingredient image where the creator immediately reacts to the problem, pulls up and uses the product dynamically while speaking fast enthusiastic Italian: \"...\" Audio: clear close-up phone mic recording, natural room acoustics, clean unobstructed frame.",
    "battuta_unica_10s_it": "copione parlato veloce completo per la clip unica da 8-10 secondi",
    "testo_hook_copertina_it": "scritta breve di 5-8 parole da aggiungere su TikTok solo nei primi 3 secondi"
  }},
  "titolo_post_it": "Titolo corto accattivante per TikTok (max 65 caratteri, ZERO hashtag, diverso dalla caption)",
  "caption_pronta_it": "2 frasi naturali italiane diverse dal titolo",
  "hashtag_italia": ["#tiktokshopitalia", "#consigliutili", "#ideeregalo", "#casaitalia", "#scopertetiktok"]
}}"""

    ris, meta = chiama_gemini_json(
        prompt=prompt,
        percorsi_immagini=immagini_contesto or None,
        temperatura=0.35,
        timeout_sec=75,
        qualita_alta=True,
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
        if not usa_persona:
            p_clean = _forza_solo_mano_pov(p_clean)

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

    ugc_in = ris.get("video_ugc_virale") or {}
    clips_out: List[Dict[str, Any]] = []
    for idx_c, cl in enumerate((ugc_in.get("clip_3_scene") or [])[:3], 1):
        if not isinstance(cl, dict):
            continue
        e_ext = idx_c > 1
        mostra_p = True
        if e_ext:
            all_flow = [f"Scene Builder -> clicca '+' in fondo alla clip -> Extend (Estendi)"]
        else:
            all_flow = ["Video -> Ingredients (Omni 1.2)", "Allega File 1 (Foto Prodotto)"]
            if usa_persona:
                all_flow.append(f"Allega Foto Avatar ({avatar['nome']})")

        clips_out.append(
            {
                "numero": idx_c,
                "titolo_clip": str(cl.get("titolo_clip") or (f"{idx_c}. + Extend {idx_c - 1}" if e_ext else "1. Clip Base")),
                "durata_sec": str(cl.get("durata_sec") or ("+5s Extend" if e_ext else "4-5s")),
                "e_estensione": e_ext,
                "mostra_prodotto": mostra_p,
                "allegati_flow": all_flow,
                "azione_it": str(cl.get("azione_it") or ""),
                "battuta_parlata_it": sanifica_testo_tiktok(str(cl.get("battuta_parlata_it") or "")),
                "prompt_google_flow_en": _blinda_video_ugc(
                    str(cl.get("prompt_google_flow_en") or ""),
                    mostra_prodotto=mostra_p,
                    e_estensione=e_ext,
                ),
            }
        )

    prompt_unico = _blinda_video_ugc(str(ugc_in.get("prompt_unico_veloce_10s_en") or ""), mostra_prodotto=True, e_estensione=False)
    battuta_unica = sanifica_testo_tiktok(str(ugc_in.get("battuta_unica_10s_it") or ""))
    hook_copertina = sanifica_testo_tiktok(
        str(ugc_in.get("testo_hook_copertina_it") or (clips_out[0]["battuta_parlata_it"][:55] if clips_out else ""))
    )

    video_ugc_out = {
        "ambientazione_it": str(ugc_in.get("ambientazione_it") or "Ambiente quotidiano italiano"),
        "clip_3_scene": clips_out,
        "prompt_unico_veloce_10s_en": prompt_unico,
        "battuta_unica_10s_it": battuta_unica,
        "testo_hook_copertina_it": hook_copertina,
        "guida_montaggio_it": (
            "ZERO stacchi finti! Genera SOLO la Clip 1 (Video -> Ingredients, allega Foto Prodotto) -> clicca 'Add to scene' -> "
            "in Scene Builder clicca '+' in fondo alla clip -> 'Extend' e incolla Passo 2 -> poi di nuovo '+' -> 'Extend' e incolla Passo 3. "
            "Faccia, voce italiana e stanza restano identici al 100% in 1 solo video continuo!"
        ),
    }

    # Mantieni campo compatibile per Telegram / export legacy
    video_out = {
        "allegati_passo_1": ["Video -> Ingredients: Foto Prodotto"] + ([f"Foto Avatar ({avatar['nome']})"] if usa_persona else []),
        "prompt_foto_iniziale": slides_out[2]["prompt_inglese"] if len(slides_out) >= 3 else "",
        "allegati_passo_2": ["Video -> Ingredients (Omni 1.2): Allega Foto Prodotto"],
        "prompt_movimento_10s": prompt_unico or (clips_out[1]["prompt_google_flow_en"] if len(clips_out) >= 2 else ""),
        "testo_0_4s": hook_copertina,
        "testo_5_10s": clips_out[-1]["battuta_parlata_it"] if clips_out else battuta_unica,
    }

    hashtag = [
        h if str(h).startswith("#") else f"#{h}"
        for h in (ris.get("hashtag_italia") or ["#tiktokshopitalia", "#scopertetiktok"])[:6]
    ]

    idea_raw = ris.get("idea_video_particolare") or {}
    idea_out = {
        "titolo_format": str(idea_raw.get("titolo_format") or "Dimostrazione UGC Rapida con Voce Italiana"),
        "perche_spacca": str(idea_raw.get("perche_spacca") or "Aggancia con voce energica e utilizzo reale nei primi 2 secondi."),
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
        "video_ugc_virale": video_ugc_out,
        "video_10_secondi": video_out,
        "titolo_post_it": titolo_post,
        "caption_pronta_it": sanifica_testo_tiktok(str(ris.get("caption_pronta_it") or "")),
        "hashtag_italia": hashtag,
    }

    # Salva direttamente nel record prodotto in dati/catalogo_prodotti.json (singola fonte di verità, zero file duplicati statici)
    aggiorna_prodotto(id_prodotto, {"piano_creativo": piano})
    return piano


def aggiorna_testi_piano(
    id_prodotto: str,
    titolo_post_it: Optional[str] = None,
    caption_pronta_it: Optional[str] = None,
    hashtag_italia: Optional[List[str]] = None,
) -> Dict[str, Any]:
    """Permette di modificare Titolo Post, Descrizione e Hashtag nella Dashboard prima di inviarli in Bozze TikTok."""
    prod = ottieni_prodotto(id_prodotto)
    if not prod or not prod.get("piano_creativo"):
        raise ValueError("Piano creativo non trovato per questo prodotto.")
    piano = dict(prod["piano_creativo"])
    if titolo_post_it is not None:
        pulito_t = sanifica_testo_tiktok(re.sub(r"#\S+", "", titolo_post_it)).strip()[:85]
        piano["titolo_post_it"] = pulito_t
    if caption_pronta_it is not None:
        piano["caption_pronta_it"] = sanifica_testo_tiktok(caption_pronta_it).strip()
    if hashtag_italia is not None:
        piano["hashtag_italia"] = [
            h if str(h).startswith("#") else f"#{h}"
            for h in hashtag_italia
            if str(h).strip()
        ][:8]
    aggiorna_prodotto(id_prodotto, {"piano_creativo": piano})
    return piano
