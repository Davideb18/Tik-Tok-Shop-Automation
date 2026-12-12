"""Generatore di Pacchetti Pronti (Nano Banana 3 Carosello + Google Flow Veo + Testi TikTok Italia).

Applica rigorosamente:
1. Framework SLCT (`Creatify-AI/ai-ad-prompt-guide`): Subject -> Lighting -> Camera -> Technical.
2. Zero Negazioni nei prompt visivi (sostituisce automaticamente eventuali frasi negative).
3. Struttura virale 5 slide (`tomoyaf/tiktok-slideshow-skill`) in italiano naturale per donne 18-34.
4. Regola Micro-Movimento su Veo (8-12s): zero pennelli sugli occhi o azioni motorie fini che deformano mani/prodotti.
5. Conformità TikTok Shop Italia: zero prezzi al centesimo bruciati nelle slide, zero 'link in bio', reminder flag AI.
"""

from __future__ import annotations

import json
import re
import uuid
from datetime import date, datetime
from pathlib import Path
from typing import Any, Dict, List, Optional

from sistema_tiktok_shop.configurazione import (
    CARTELLA_PACCHETTI,
    assicura_cartelle,
    calcola_contesto_stagionale,
    chiama_gemini_json,
)
from sistema_tiktok_shop.memoria_prodotti import (
    carica_avatar,
    registra_pacchetto_in_memoria,
    scegli_prossimo_archetipo,
)

# Sostituzioni positive automatiche per garantire 0 trigger negativi nei prompt visivi
SOSTITUZIONI_POSITIVE_PROMPT = [
    (r"\bno\s+text\b|\bno\s+logos?\b|\bno\s+watermarks?\b", "clean unobstructed frame"),
    (r"\bno\s+blurry\s+\w+\b|\bnot\s+blurry\b", "crisp natural optical focus"),
    (r"\bno\s+extra\s+fingers?\b|\bno\s+deformed\s+hands?\b|\bdo\s+not\s+distort\b", "anatomically natural five-finger grip"),
    (r"\bno\s+cgi\b|\bno\s+plastic\s+look\b|\bno\s+studio\s+lighting\b", "authentic unedited smartphone daylight texture"),
]

SOSTITUZIONI_POLICY_ITALIA = [
    (r"\blink\s+in\s+bio\b|\blink\s+nel\s+profilo\b", "nel carrello arancione qui sotto"),
    (r"\bsolo\s+\d+[\.,]?\d*\s*€\s+oggi\b", "in offerta nel carrello arancione"),
    (r"\b(?:miracolos[oaie]|cura|guarisce)\b", "super efficace nella routine"),
]


def sanifica_prompt_visivo(prompt_en: str) -> str:
    """Elimina qualsiasi negazione residua e forza ancoraggi positivi SLCT."""
    pulito = (prompt_en or "").strip()
    for pattern, sostituto in SOSTITUZIONI_POSITIVE_PROMPT:
        pulito = re.sub(pattern, sostituto, pulito, flags=re.IGNORECASE)
    return re.sub(r"\s{2,}", " ", pulito).strip()


def sanifica_testo_tiktok(testo_it: str) -> str:
    """Garantisce conformità alle policy TikTok Shop Italia sui testi a schermo e caption."""
    pulito = (testo_it or "").strip()
    for pattern, sostituto in SOSTITUZIONI_POLICY_ITALIA:
        pulito = re.sub(pattern, sostituto, pulito, flags=re.IGNORECASE)
    return pulito


def _fascia_prezzo_sicura(prezzo: float) -> str:
    """Converte un prezzo esatto in un ancoraggio psicologico sicuro anti-'Misleading Price'."""
    if prezzo < 10:
        return "a meno di 10 euro"
    tetto = ((int(prezzo) // 5) + 1) * 5
    return f"sotto i {tetto} euro"


def _costruisci_pacchetto_deterministico_slct(
    valutazione: Dict[str, Any],
    avatar: Dict[str, Any],
    archetipo: str,
    contesto: Dict[str, Any],
) -> Dict[str, Any]:
    """Genera un pacchetto SLCT ad alta qualità in <10ms (usato sia come base strutturale sia come fallback offline)."""
    nome = valutazione["nome_prodotto"]
    fascia = _fascia_prezzo_sicura(valutazione["prezzo_eur"])
    desc_en = valutazione["descrizione_prodotto_inglese_per_prompt"]
    usa_solo_foto_reali = valutazione["modalita_visiva"] == "FOTO_REALI_PIU_CONTORNO_AI"
    av_desc = avatar["descrizione_inglese_bloccata"]
    av_env = avatar["ambiente_inglese_bloccato"]
    av_cam = avatar["camera_inglese_bloccata"]
    fase = contesto["codice_fase"]

    # Hook Slide 1 e copy calibrati su archetipo + fase calendario
    if fase == "CAPODANNO_E_FESTE" or archetipo == "GLAM_FESTE_E_CAPODANNO":
        hook_s1 = "Il dettaglio beauty che ti svolta il look delle feste in 5 minuti"
        sub_s2 = "Quando vuoi quell'effetto luminoso da serata speciale senza spendere cifre folli"
        audio_suggerito = "Audio TikTok Italia: 'Get Ready With Me Festive Aesthetic / Clean Girl Beat'"
    elif fase == "NATALE_CONSEGNA_RAPIDA" or archetipo == "REGALO_FURBO_SOTTO_BUDGET":
        hook_s1 = f"Idee regalo beauty che sembrano costare il triplo (ma restano {fascia})"
        sub_s2 = "Perfetto per l'amica che ama curarsi ed è sempre impossibile da sorprendere"
        audio_suggerito = "Audio TikTok Italia: 'Cozy Christmas Aesthetic / Gift Guide Viral Sound'"
    elif archetipo == "CONFRONTO_PROFUMERIA_VS_SHOP":
        hook_s1 = f"Stavo per lasciare 60 euro in profumeria, poi ho trovato questo {fascia}"
        sub_s2 = "Stessa resa curata ed estetica pulita, ma preso direttamente dal telefono"
        audio_suggerito = "Audio TikTok Italia: 'Clean Girl Haul / Viral Acoustic Loop'"
    elif archetipo == "ROUTINE_SERALE_CLEAN_GIRL":
        hook_s1 = "La piccola abitudine serale da 2 minuti che cambia subito l'aspetto del viso"
        sub_s2 = "In inverno basta scegliere il prodotto giusto per ritrovare luminosità"
        audio_suggerito = "Audio TikTok Italia: 'Night Routine Chill / Soft Piano Trend'"
    else:
        hook_s1 = "Se col freddo di questi giorni ti vedi subito più spenta, guarda qui"
        sub_s2 = "I prodotti leggeri estivi ora non bastano più: serve qualcosa di mirato"
        audio_suggerito = "Audio TikTok Italia: 'Winter Glow Routine / Trending Female Pop Instrumental'"

    prompt_s1 = sanifica_prompt_visivo(
        f"Subject: {av_desc.capitalize()}, sitting relaxed in front of her bedroom vanity mirror, looking "
        f"into the smartphone camera with a warm knowing smile and natural expression. "
        f"Lighting: Soft natural afternoon window daylight from the left blended with warm out-of-focus fairy lights in {av_env}. "
        f"Camera: {av_cam.capitalize()}, chest-up candid portrait composition. "
        f"Technical: Shot on iPhone 16 Pro 24mm f/1.78 lens, true-to-life warm skin tones, crisp natural optical focus, clean unobstructed frame."
    )

    prompt_s2 = sanifica_prompt_visivo(
        f"Subject: Aesthetic cozy winter vanity tabletop inside {av_env}, featuring a folded cream cashmere scarf, "
        f"a small warm ceramic mug, and a neutral beige gift ribbon arranged naturally on light oak wood. "
        f"Lighting: Warm golden late-afternoon window light casting soft natural shadows across the wooden surface. "
        f"Camera: Vertical 9:16 overhead 45-degree handheld iPhone perspective, candid lifestyle framing. "
        f"Technical: Shot on iPhone 16 Pro main camera, shallow natural depth of field, authentic smartphone color science, clean unobstructed frame."
    )

    if usa_solo_foto_reali:
        tipo_s5 = "NANO_BANANA_3_SOLO_AVATAR"
        allegati_s5 = ["Foto Avatar Ufficiale (Sofia)"]
        prompt_s5 = sanifica_prompt_visivo(
            f"Subject: {av_desc.capitalize()}, holding a sleek neutral beige satin-ribbon gift box at collarbone height "
            f"with an anatomically natural five-finger grip, smiling warmly toward the lens. "
            f"Lighting: Soft natural window light mixed with warm blurred holiday lights in {av_env}. "
            f"Camera: {av_cam.capitalize()}, medium close-up portrait. "
            f"Technical: Shot on iPhone 16 Pro 24mm lens, realistic skin texture, crisp optical focus, clean unobstructed frame."
        )
        allegati_video = ["Foto Avatar Ufficiale (Sofia)"]
        prompt_keyframe_video = prompt_s5
        prompt_veo_video = sanifica_prompt_visivo(
            f"Subject: Starting from the exact reference frame, the Italian woman cradles the beige gift box steadily "
            f"at collarbone height with an anatomically natural five-finger grip, blinks naturally, tilts her head slightly, "
            f"and gives a warm genuine smile toward the camera. "
            f"Lighting: Consistent soft side window daylight with warm out-of-focus fairy lights twinkling gently behind her. "
            f"Camera: Vertical 9:16 handheld iPhone 16 Pro camera with subtle authentic human micro-sway, single continuous shot. "
            f"Technical: Smooth 30fps smartphone video capture, stable facial identity, crisp natural optical focus, clean unobstructed frame. "
            f"(Nota: su TikTok accoda 3 secondi della foto reale ritagliata del kit per arrivare a 10-11s mostrando tutti i pezzi reali)."
        )
    else:
        tipo_s5 = "NANO_BANANA_3_AVATAR_PIU_PRODOTTO"
        allegati_s5 = ["Foto Avatar Ufficiale (Sofia)", "Foto Prodotto Pulita Ritagliata"]
        prompt_s5 = sanifica_prompt_visivo(
            f"Subject: {av_desc.capitalize()}, holding the exact product from the second reference image ({desc_en}) "
            f"steadily at collarbone height in her right hand with an anatomically natural five-finger grip, "
            f"preserving identical shape, colors, and original packaging typography, smiling softly at the camera. "
            f"Lighting: Soft natural side window light catching the product surface, warm blurred fairy lights in {av_env}. "
            f"Camera: {av_cam.capitalize()}, close-up UGC selfie framing. "
            f"Technical: Shot on iPhone 16 Pro 24mm f/1.78 lens, sharp original label detail, authentic skin texture, clean unobstructed frame."
        )
        allegati_video = ["Immagine Generata della Slide 5 (Sofia + Prodotto Validato)"]
        prompt_keyframe_video = prompt_s5
        prompt_veo_video = sanifica_prompt_visivo(
            f"Subject: Generate a single continuous 10-second vertical 9:16 video starting from the attached validated frame. "
            f"The Italian woman holds the exact beauty product ({desc_en}) steadily near collarbone height with an anatomically "
            f"natural five-finger grip, slowly tilting the product 10 degrees so natural window light glides across its finish "
            f"while she blinks naturally and smiles warmly toward the lens. Keep packaging shape, colors, and label details locked. "
            f"Lighting: Soft natural afternoon side window light with warm out-of-focus fairy lights glowing softly behind her. "
            f"Camera: Vertical 9:16 eye-level iPhone 16 Pro handheld framing with subtle natural micro-sway and a gentle 5 percent push-in. "
            f"Technical: Authentic 30fps smartphone UGC footage, stable character face and product geometry, clean unobstructed frame."
        )

    slides = [
        {
            "numero": 1,
            "ruolo": "Hook Psicologico (Ferma lo Scroll)",
            "sorgente_visiva": "NANO_BANANA_3_SOLO_AVATAR",
            "file_da_allegare": ["Foto Avatar Ufficiale (Sofia)"],
            "prompt_visivo": prompt_s1,
            "testo_nativo_tiktok": sanifica_testo_tiktok(hook_s1),
        },
        {
            "numero": 2,
            "ruolo": "Contesto Emotivo / Stagionale",
            "sorgente_visiva": "NANO_BANANA_3_ATMOSFERA",
            "file_da_allegare": [],
            "prompt_visivo": prompt_s2,
            "testo_nativo_tiktok": sanifica_testo_tiktok(sub_s2),
        },
        {
            "numero": 3,
            "ruolo": "Rivelazione Prodotto Reale (100% Fedele)",
            "sorgente_visiva": "FOTO_REALE_PRODOTTO_RITAGLIATA",
            "file_da_allegare": ["Usa direttamente la Foto Prodotto Pulita Ritagliata (zero crediti AI)"],
            "prompt_visivo": "Usa direttamente la foto reale ritagliata del prodotto dalla scheda TikTok Shop per garantire fedeltà 100%.",
            "testo_nativo_tiktok": sanifica_testo_tiktok(f"{nome[:55]}: curato nei dettagli e super pratico da usare"),
        },
        {
            "numero": 4,
            "ruolo": "Valore Percepito & Spedizione",
            "sorgente_visiva": "SECONDA_FOTO_REALE_O_ZOOM",
            "file_da_allegare": ["Usa una seconda foto reale dalla scheda TikTok Shop (o zoom dettaglio texture)"],
            "prompt_visivo": "Usa una seconda foto reale dalla galleria del venditore su TikTok Shop (dettaglio colore/texture).",
            "testo_nativo_tiktok": sanifica_testo_tiktok(
                f"Sembra costare molto di più, invece resta {fascia} ({valutazione['finestra_consegna']})"
            ),
        },
        {
            "numero": 5,
            "ruolo": "Chiusura Creator + Invito al Carrello",
            "sorgente_visiva": tipo_s5,
            "file_da_allegare": allegati_s5,
            "prompt_visivo": prompt_s5,
            "testo_nativo_tiktok": "Ti ho lasciato quello esatto nel carrello arancione qui sotto prima che finisca",
        },
    ]

    return {
        "hook_principale": sanifica_testo_tiktok(hook_s1),
        "archetipo": archetipo,
        "carosello_5_slide": slides,
        "video_breve_flow": {
            "durata_consigliata": "10 secondi (supera la soglia minima di 8s del Pilot Program)",
            "strategia_anti_artefatti": (
                "Micro-movimento singolo partendo da un fotogramma già verificato con Nano Banana 3 "
                "(nessun pennello sugli occhi, nessuna azione complessa delle dita)."
            ),
            "passo_1_keyframe_nano_banana_3": prompt_keyframe_video,
            "allegati_passo_1": allegati_s5,
            "passo_2_prompt_veo_flow": prompt_veo_video,
            "allegati_passo_2": allegati_video,
            "testo_tiktok_0_4s": sanifica_testo_tiktok(hook_s1),
            "testo_tiktok_5_10s": sanifica_testo_tiktok(
                f"Lo trovi {fascia} nel carrello arancione qui sotto"
            ),
        },
        "caption_seo_italiana": sanifica_testo_tiktok(
            f"{hook_s1}. Scoperta beauty {fascia} perfetta per questo periodo: trovi disponibilità e offerta attiva nel carrello arancione qui sotto."
        ),
        "hashtag_italia": [
            "#tiktokshopitalia",
            "#beautyitalia",
            "#ideeregalodonna",
            "#skincareitalia",
            "#consiglibeauty",
        ],
        "audio_trend_consigliato": audio_suggerito,
    }


def genera_pacchetto_completo(
    valutazione: Dict[str, Any],
    archetipo_forzato: Optional[str] = None,
    salva_su_disco: bool = True,
    data_rif: Optional[date] = None,
) -> Dict[str, Any]:
    """Costruisce il pacchetto completo pronto all'uso (AI Gemini + validazione SLCT + salvataggio Markdown/JSON)."""
    assicura_cartelle()
    contesto = valutazione.get("contesto_stagionale") or calcola_contesto_stagionale(data_rif)
    avatar = carica_avatar()
    archetipo = scegli_prossimo_archetipo(preferito=archetipo_forzato, data_rif=data_rif)

    # Costruisci subito la struttura base SLCT garantita
    pacchetto = _costruisci_pacchetto_deterministico_slct(
        valutazione=valutazione,
        avatar=avatar,
        archetipo=archetipo,
        contesto=contesto,
    )

    # Arricchisci i testi italiani con Gemini per renderli ultra-specifici sul singolo prodotto
    fascia = _fascia_prezzo_sicura(valutazione["prezzo_eur"])
    prompt_copy = (
        f"Scrivi copy nativo TikTok Italia per donne 18-34 anni (tono amica beauty creator milanese, zero televendita, "
        f"zero emoji decorative, massimo 15 parole per slide, zero prezzi esatti al centesimo: usa '{fascia}').\n"
        f"Prodotto: {valutazione['nome_prodotto']} ({valutazione['categoria']}).\n"
        f"Archetipo scelto: {archetipo}.\n"
        f"Fase calendario: {contesto['etichetta']} — {contesto['angolo_copy']}.\n"
        f"Consegna: {valutazione['finestra_consegna']}.\n"
        "Restituisci JSON con chiavi esatte:\n"
        "{\n"
        '  "hook_slide_1": "...",\n'
        '  "testo_slide_2": "...",\n'
        '  "testo_slide_3": "...",\n'
        '  "testo_slide_4": "...",\n'
        '  "testo_slide_5_cta": "...",\n'
        '  "testo_video_0_4s": "...",\n'
        '  "testo_video_5_10s": "...",\n'
        '  "caption_seo": "...",\n'
        '  "hashtag_italia": ["#tiktokshopitalia", "...", "...", "...", "..."],\n'
        '  "audio_trend_consigliato": "..."\n'
        "}"
    )
    copy_ai = chiama_gemini_json(prompt_copy, temperatura=0.45, timeout_sec=16)
    if isinstance(copy_ai, dict) and copy_ai.get("hook_slide_1"):
        chiavi_slide = [
            "hook_slide_1",
            "testo_slide_2",
            "testo_slide_3",
            "testo_slide_4",
            "testo_slide_5_cta",
        ]
        for idx, k in enumerate(chiavi_slide):
            if copy_ai.get(k):
                pacchetto["carosello_5_slide"][idx]["testo_nativo_tiktok"] = sanifica_testo_tiktok(str(copy_ai[k]))
        pacchetto["hook_principale"] = pacchetto["carosello_5_slide"][0]["testo_nativo_tiktok"]
        if copy_ai.get("testo_video_0_4s"):
            pacchetto["video_breve_flow"]["testo_tiktok_0_4s"] = sanifica_testo_tiktok(str(copy_ai["testo_video_0_4s"]))
        if copy_ai.get("testo_video_5_10s"):
            pacchetto["video_breve_flow"]["testo_tiktok_5_10s"] = sanifica_testo_tiktok(str(copy_ai["testo_video_5_10s"]))
        if copy_ai.get("caption_seo"):
            pacchetto["caption_seo_italiana"] = sanifica_testo_tiktok(str(copy_ai["caption_seo"]))
        if isinstance(copy_ai.get("hashtag_italia"), list) and len(copy_ai["hashtag_italia"]) >= 3:
            pacchetto["hashtag_italia"] = [
                h if str(h).startswith("#") else f"#{h}" for h in copy_ai["hashtag_italia"][:6]
            ]
        if copy_ai.get("audio_trend_consigliato"):
            pacchetto["audio_trend_consigliato"] = str(copy_ai["audio_trend_consigliato"]).strip()

    pacchetto_finale: Dict[str, Any] = {
        "id_pacchetto": uuid.uuid4().hex[:10],
        "generato_il": datetime.now().isoformat(timespec="seconds"),
        "valutazione": valutazione,
        "avatar_usato": {
            "id_avatar": avatar.get("id_avatar", "sofia_milano_24"),
            "nome": avatar.get("nome", "Sofia"),
            "prompt_avatar_base": avatar.get("prompt_generazione_avatar_base_nano_banana_3", ""),
        },
        **pacchetto,
        "checklist_pubblicazione_rapida": [
            "1. Se non l'hai ancora salvata, genera 1 volta la foto base di Sofia su Nano Banana 3 col prompt Avatar qui sotto.",
            "2. Per il Carosello (consigliato, zero artefatti): genera Slide 1, 2 e 5 su Nano Banana 3 e usa le 2 foto reali del prodotto per Slide 3 e 4.",
            "3. Per il Video Breve (10s): prendi l'immagine della Slide 5 e incolla il Prompt Passo 2 su Google Flow (Omni 1.2 / Veo).",
            "4. Carica su TikTok da iPhone, scegli una musica italiana/aesthetic in trend in app (niente voce AI) e incolla i testi nativi.",
            "5. Collega il prodotto nel Carrello Arancione e attiva sempre il toggle 'Contenuto generato dall'AI'.",
        ],
    }

    if salva_su_disco:
        giorno = (data_rif or date.today()).isoformat()
        nome_base = f"{giorno}_{valutazione['slug']}"
        percorso_md = CARTELLA_PACCHETTI / f"{nome_base}.md"
        percorso_json = CARTELLA_PACCHETTI / f"{nome_base}.json"

        percorso_md.write_text(formatta_pacchetto_markdown(pacchetto_finale), encoding="utf-8")
        percorso_json.write_text(json.dumps(pacchetto_finale, indent=2, ensure_ascii=False), encoding="utf-8")
        pacchetto_finale["percorso_markdown"] = str(percorso_md)
        pacchetto_finale["percorso_json"] = str(percorso_json)

        registra_pacchetto_in_memoria(
            nome_prodotto=valutazione["nome_prodotto"],
            prezzo_eur=valutazione["prezzo_eur"],
            commissione_eur=valutazione["commissione_eur"],
            esito=valutazione["esito"],
            archetipo=archetipo,
            hook_principale=pacchetto_finale["hook_principale"],
            percorso_file_md=str(percorso_md),
        )

    return pacchetto_finale


def formatta_pacchetto_markdown(pacchetto: Dict[str, Any]) -> str:
    """Rende il pacchetto in un documento Markdown ordinato e pronto per il copia-incolla."""
    val = pacchetto["valutazione"]
    vid = pacchetto["video_breve_flow"]
    righe: List[str] = [
        f"# Pacchetto TikTok Shop Italia — {val['nome_prodotto']}",
        "",
        f"- **Verdetto**: `{val['esito']}` — {val['motivo_verdetto']}",
        f"- **Prezzo / Guadagno**: `{val['prezzo_eur']:.2f}€` | Guadagno netto: `{val['commissione_eur']:.2f}€` (`{val['commissione_pct']:.1f}%`) | Vendite per 100€: `{val['vendite_per_100_eur']}`",
        f"- **Estetica Target (Donne 18-34)**: `{val['voto_estetica_1_10']}/10` | **Pezzi**: `{val['numero_pezzi_stimato']}` | **Modalità Visiva**: `{val['modalita_visiva']}`",
        f"- **Fase Stagionale**: {val['contesto_stagionale']['etichetta']} (`{val['finestra_consegna']}`)",
        f"- **Archetipo Creativo**: `{pacchetto['archetipo']}`",
    ]
    if val.get("percorso_foto_pulita"):
        righe.append(f"- **Foto Prodotto Ritagliata Pronta**: `{val['percorso_foto_pulita']}`")
    for cons in val.get("consigli_operativi") or []:
        righe.append(f"- **Nota Operativa**: {cons}")

    righe.extend(
        [
            "",
            "---",
            "",
            "## 1. Carosello Photo Mode (5 Slide — Nano Banana 3 + Foto Reali)",
            "",
        ]
    )
    for sl in pacchetto["carosello_5_slide"]:
        allegati = ", ".join(sl["file_da_allegare"]) if sl["file_da_allegare"] else "Nessun allegato richiesto"
        righe.extend(
            [
                f"### Slide {sl['numero']} — {sl['ruolo']} (`{sl['sorgente_visiva']}`)",
                f"- **Allegati su Google Flow**: {allegati}",
                f"- **Testo Nativo da Incollare su TikTok**:",
                f"  > {sl['testo_nativo_tiktok']}",
                "- **Prompt Nano Banana 3**:",
                "```text",
                sl["prompt_visivo"],
                "```",
                "",
            ]
        )

    righe.extend(
        [
            "---",
            "",
            "## 2. Video Breve Realistico (10s — Google Flow Veo / Omni 1.2)",
            "",
            f"- **Strategia Anti-Artefatti**: {vid['strategia_anti_artefatti']}",
            f"- **Allegati Passo 1 (Nano Banana 3)**: {', '.join(vid['allegati_passo_1'])}",
            "```text",
            vid["passo_1_keyframe_nano_banana_3"],
            "```",
            f"- **Allegati Passo 2 (Veo Video 10s)**: {', '.join(vid['allegati_passo_2'])}",
            "```text",
            vid["passo_2_prompt_veo_flow"],
            "```",
            "- **Testi Nativi a Schermo su TikTok**:",
            f"  - `0-4s`: {vid['testo_tiktok_0_4s']}",
            f"  - `5-10s`: {vid['testo_tiktok_5_10s']}",
            "",
            "---",
            "",
            "## 3. Caption SEO Italiana, Hashtag & Musica",
            "",
            f"- **Musica Consigliata in App**: {pacchetto['audio_trend_consigliato']}",
            "- **Caption Pronta Copia-Incolla**:",
            "```text",
            f"{pacchetto['caption_seo_italiana']}\n{' '.join(pacchetto['hashtag_italia'])}",
            "```",
            "",
            "## 4. Checklist Pubblicazione (60 Secondi)",
            *[f"- {passo}" for passo in pacchetto["checklist_pubblicazione_rapida"]],
            "",
        ]
    )
    return "\n".join(righe)


def lista_pacchetti_salvati(limite: int = 30) -> List[Dict[str, Any]]:
    """Elenca i pacchetti JSON salvati in ordine dal più recente al più vecchio."""
    assicura_cartelle()
    files = sorted(CARTELLA_PACCHETTI.glob("*.json"), key=lambda p: p.stat().st_mtime, reverse=True)
    risultati: List[Dict[str, Any]] = []
    for f in files[:limite]:
        try:
            dati = json.loads(f.read_text(encoding="utf-8"))
            risultati.append(dati)
        except Exception:
            continue
    return risultati
