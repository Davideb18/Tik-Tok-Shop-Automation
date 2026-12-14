"""Catalogo Prodotti Multi-Foto, Importazione Classifiche e Motore di Punteggio Mercato Italia.

Basato sui dati reali TikTok Shop Italia (scontrino impulso 12-32 EUR) e sulle evidenze affiliate:
- Premia gli OGGETTI AUTO-ESPLICATIVI (beauty tools solidi, accessori cozy/casa/scrivania, idee regalo)
  che vendono subito visivamente senza richiedere prova chimica sulla pelle.
- Penalizza liquidi/creme viso quando l'utente non ha il campione fisico reale da filmare.
- Riconosce i prezzi 'Offerta Benvenuto Nuovo Utente' (es. 0,70 EUR) calcolando la resa sul prezzo vero.
- Unisce da 1 a 10 foto/screenshot dello stesso prodotto scegliendo la foto più pulita come riferimento.
"""

from __future__ import annotations

from datetime import date, datetime
import json
import math
import os
from pathlib import Path
import re
import shutil
import tempfile
from typing import Any, Dict, List, Optional, Tuple
import urllib.request
import uuid
import xml.etree.ElementTree as ET

from .gemini_api import (
    CARTELLA_DATI,
    CARTELLA_PACCHETTI,
    ErroreGemini,
    assicura_cartelle,
    chiama_gemini_json,
    contesto_ssl,
    fase_calendario,
)
from .ritaglio_foto import ritaglia_foto_prodotto

FILE_CATALOGO = CARTELLA_DATI / "catalogo_prodotti.json"
FILE_LEZIONI = CARTELLA_DATI / "lezioni_conversione.json"
CARTELLA_PRODOTTI_MEDIA = CARTELLA_DATI / "prodotti"

PAROLE_RISCHIO_BAN = (
    "dimagran",
    "brucia grassi",
    "pillol",
    "farmac",
    "cura medica",
    "sbiancante denti",
    "integratore miracol",
)

PAROLE_LIQUIDI_PELLE = (
    "siero",
    "crema viso",
    "fondotinta",
    "correttore",
    "mascara",
    "contorno occhi",
    "tonico viso",
    "acido ialuronico",
    "retinolo",
    "peeling",
    "detergente viso",
)


def _assicura_storage_catalogo() -> None:
    assicura_cartelle()
    CARTELLA_PRODOTTI_MEDIA.mkdir(parents=True, exist_ok=True)


def _scrivi_json_atomico(percorso: Path, dati: Any) -> None:
    _assicura_storage_catalogo()
    fd, tmp = tempfile.mkstemp(dir=str(percorso.parent), prefix=".tmp_", suffix=".json")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fp:
            json.dump(dati, fp, indent=2, ensure_ascii=False)
        os.replace(tmp, percorso)
    except Exception:
        if os.path.exists(tmp):
            os.unlink(tmp)
        raise


def _numero(val: Any) -> Optional[float]:
    if val is None or val == "":
        return None
    if isinstance(val, (int, float)):
        return float(val)
    m = re.search(r"-?\d+(?:[.,]\d+)?", str(val))
    return float(m.group(0).replace(",", ".")) if m else None


def _booleano(val: Any) -> bool:
    if isinstance(val, str):
        return val.strip().lower() in ("true", "si", "sì", "yes", "1")
    return bool(val)


def _slug(testo: str) -> str:
    return (re.sub(r"[^a-z0-9]+", "-", (testo or "prodotto").lower()).strip("-")[:44] or "prodotto").strip("-")


def carica_catalogo() -> List[Dict[str, Any]]:
    _assicura_storage_catalogo()
    if not FILE_CATALOGO.exists():
        _scrivi_json_atomico(FILE_CATALOGO, [])
        return []
    try:
        dati = json.loads(FILE_CATALOGO.read_text(encoding="utf-8"))
        if isinstance(dati, list):
            return dati
    except Exception:
        pass
    return []


def salva_catalogo(prodotti: List[Dict[str, Any]]) -> None:
    _scrivi_json_atomico(FILE_CATALOGO, prodotti)


def ottieni_prodotto(id_prodotto: str) -> Optional[Dict[str, Any]]:
    for p in carica_catalogo():
        if p.get("id_prodotto") == id_prodotto:
            return p
    return None


def aggiorna_prodotto(id_prodotto: str, campi: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    catalogo = carica_catalogo()
    aggiornato = None
    for idx, p in enumerate(catalogo):
        if p.get("id_prodotto") == id_prodotto:
            p.update(campi)
            catalogo[idx] = p
            aggiornato = p
            break
    if aggiornato is not None:
        salva_catalogo(catalogo)
    return aggiornato


def elimina_prodotto(id_prodotto: str) -> bool:
    catalogo = carica_catalogo()
    rimosso = next((p for p in catalogo if p.get("id_prodotto") == id_prodotto), None)
    if rimosso is None:
        return False
    nuovo = [p for p in catalogo if p.get("id_prodotto") != id_prodotto]
    salva_catalogo(nuovo)
    cartella_p = CARTELLA_PRODOTTI_MEDIA / id_prodotto
    if cartella_p.exists():
        shutil.rmtree(cartella_p, ignore_errors=True)
    cartella_sl = CARTELLA_PACCHETTI / f"slide_pronte_{id_prodotto}"
    if cartella_sl.exists():
        shutil.rmtree(cartella_sl, ignore_errors=True)
    piano = rimosso.get("piano_creativo") or {}
    md_path = piano.get("percorso_markdown")
    if md_path:
        Path(md_path).unlink(missing_ok=True)
        Path(str(md_path).replace(".md", ".json")).unlink(missing_ok=True)
    return True


def pulisci_residui_orfani() -> Dict[str, int]:
    """Elimina cartelle prodotto/slide e file statici .md/.json non più collegati ad alcun prodotto in catalogo."""
    ids_attivi = {str(p.get("id_prodotto") or "") for p in carica_catalogo()}
    cartelle_prod_rimosse = 0
    cartelle_slide_rimosse = 0
    file_statici_rimossi = 0

    if CARTELLA_PRODOTTI_MEDIA.exists():
        for d in CARTELLA_PRODOTTI_MEDIA.iterdir():
            if d.is_dir() and d.name not in ids_attivi:
                shutil.rmtree(d, ignore_errors=True)
                cartelle_prod_rimosse += 1

    if CARTELLA_PACCHETTI.exists():
        for item in CARTELLA_PACCHETTI.iterdir():
            if item.is_dir() and item.name.startswith("slide_pronte_"):
                pid = item.name[len("slide_pronte_") :]
                if pid not in ids_attivi:
                    shutil.rmtree(item, ignore_errors=True)
                    cartelle_slide_rimosse += 1
            elif item.is_file() and item.suffix.lower() in (".md", ".json"):
                item.unlink(missing_ok=True)
                file_statici_rimossi += 1

    return {
        "cartelle_prodotti_orfane_rimosse": cartelle_prod_rimosse,
        "cartelle_slide_orfane_rimosse": cartelle_slide_rimosse,
        "file_statici_duplicati_rimossi": file_statici_rimossi,
    }


def carica_lezioni_conversione() -> List[Dict[str, Any]]:
    _assicura_storage_catalogo()
    if not FILE_LEZIONI.exists():
        return []
    try:
        d = json.loads(FILE_LEZIONI.read_text(encoding="utf-8"))
        return d if isinstance(d, list) else []
    except Exception:
        return []


def _deduci_tipo_dimostrazione(nome: str, categoria: str, suggerito_ai: str = "") -> str:
    s = (suggerito_ai or "").strip().upper()
    if s in ("OGGETTO_AUTOESPLICATIVO", "ESTETICO_COLORE", "RICHIEDE_PROVA_PELLE"):
        return s
    testo = f"{nome} {categoria}".lower()
    if any(k in testo for k in PAROLE_LIQUIDI_PELLE):
        return "RICHIEDE_PROVA_PELLE"
    if any(k in testo for k in ("palette", "ombrett", "gloss", "rossett", "profum")):
        return "ESTETICO_COLORE"
    return "OGGETTO_AUTOESPLICATIVO"


def calcola_punteggio_e_strategia(
    dati: Dict[str, Any],
    ha_campione_fisico: bool = False,
    data_rif: Optional[date] = None,
) -> Dict[str, Any]:
    """Valuta un prodotto da 0 a 100 secondo le regole reali di conversione TikTok Shop Italia."""
    contesto = fase_calendario(data_rif)
    nome = str(dati.get("nome_prodotto") or "").strip()
    if not nome:
        raise ValueError("Nome prodotto mancante.")

    categoria = str(dati.get("categoria") or "Accessori & Casa").strip()
    venditore = str(dati.get("venditore") or "").strip()

    prezzo_visibile = _numero(dati.get("prezzo_visibile_eur"))
    if prezzo_visibile is None:
        prezzo_visibile = _numero(dati.get("prezzo_eur"))
    prezzo_listino = _numero(dati.get("prezzo_listino_eur"))

    # Smaschera il prezzo 'Offerta Benvenuto Nuovo Utente' (< 2.50 EUR con prezzo barrato più alto)
    era_coupon_benvenuto = False
    prezzo_reale = prezzo_visibile
    if prezzo_visibile is not None and prezzo_visibile < 2.50:
        era_coupon_benvenuto = True
        if prezzo_listino is not None and prezzo_listino >= 3.50:
            prezzo_reale = prezzo_listino

    comm_visibile = _numero(dati.get("commissione_eur"))
    comm_pct = _numero(dati.get("commissione_pct"))

    # Stima guadagno reale ricorrente
    comm_reale = comm_visibile
    if prezzo_reale and prezzo_reale > 0:
        if era_coupon_benvenuto and prezzo_listino and prezzo_visibile and prezzo_visibile > 0 and comm_visibile:
            rapporto = comm_visibile / prezzo_visibile
            pct_effettiva = comm_pct if (comm_pct and comm_pct > 0) else min(max(rapporto * 100.0, 8.0), 25.0)
            comm_pct = round(pct_effettiva, 1)
            comm_reale = round(prezzo_reale * (pct_effettiva / 100.0), 2)
        elif comm_reale and (not comm_pct or comm_pct <= 0):
            comm_pct = round((comm_reale / prezzo_reale) * 100.0, 1)
        elif comm_pct and comm_pct > 0 and (not comm_reale or comm_reale <= 0):
            comm_reale = round(prezzo_reale * (comm_pct / 100.0), 2)

    pezzi = max(int(_numero(dati.get("numero_pezzi")) or 1), 1)
    estetica = _numero(dati.get("voto_estetica_1_10"))
    estetica = round(min(max(estetica, 1.0), 10.0), 1) if estetica is not None else 7.8
    vendite_lette = str(dati.get("vendite_lette") or "").strip()
    views_video_top = str(dati.get("views_video_top") or "").strip()
    consegna = str(dati.get("finestra_consegna") or "").strip()
    campione = _booleano(dati.get("campione_disponibile"))
    sped_gratis = _booleano(dati.get("spedizione_gratuita"))
    difetto = str(dati.get("difetto_o_trappola") or "").strip()

    tipo_dim = _deduci_tipo_dimostrazione(nome, categoria, str(dati.get("tipo_dimostrazione") or ""))
    parola_ban = next((kw for kw in PAROLE_RISCHIO_BAN if kw in f"{nome} {categoria}".lower()), None)

    # 1. Voto Dimostrabilità Visiva (0 - 40 punti)
    if tipo_dim == "OGGETTO_AUTOESPLICATIVO":
        pt_dim = 38 if pezzi <= 3 else 33
        spiegazione_dim = "Oggetto visivo auto-esplicativo: chi guarda capisce subito a cosa serve senza dover vedere test sulla pelle."
    elif tipo_dim == "ESTETICO_COLORE":
        pt_dim = 28 if pezzi <= 3 else 24
        spiegazione_dim = "Prodotto estetico/colore: funziona bene mostrando colori, dettagli e confezione, evitando finte applicazioni sul viso."
    else:
        if ha_campione_fisico:
            pt_dim = 31
            spiegazione_dim = "Prodotto pelle/viso con campione fisico disponibile per ripresa reale."
        else:
            pt_dim = 12
            spiegazione_dim = (
                "Richiede prova reale sulla pelle: i caroselli o video senza test dal vivo convertono pochissimo su creme e sieri."
            )

    # 2. Voto Economico & Scontrino Italia (0 - 25 punti)
    fascia_economica = "DA_VERIFICARE"
    if prezzo_reale is None:
        pt_eco = 15
    elif 11.0 <= prezzo_reale <= 33.0 and (comm_reale is None or comm_reale >= 1.50):
        pt_eco = 24 if (comm_reale and comm_reale >= 2.50) else 21
        fascia_economica = "PROFITTO_IDEALE"
    elif prezzo_reale < 11.0:
        if (comm_reale and comm_reale >= 0.60) or era_coupon_benvenuto or sped_gratis or campione:
            pt_eco = 17
            fascia_economica = "ALTO_VOLUME_FACILE"
        else:
            pt_eco = 11
            fascia_economica = "MARGINE_PICCOLO"
    elif prezzo_reale > 33.0:
        pt_eco = 18 if (comm_reale and comm_reale >= 4.50) else 9
        fascia_economica = "PREZZO_IMPEGNATIVO"
    else:
        pt_eco = 10
        fascia_economica = "COMMISSIONE_BASSA"

    # 3. Voto Estetica & Tempismo Stagionale (0 - 20 punti)
    pt_est = int(round((estetica / 10.0) * 14.0))
    pt_stag = 5
    if contesto["codice"] == "NATALE_CONSEGNA_RAPIDA" and consegna:
        # Se consegna supera il 24 dicembre penalizza solo l'angolo regalo Natale, ma avvisa
        if any(g in consegna for g in ("25", "26", "27", "28", "29", "30", "gen")):
            pt_stag = 2
    pt_tempismo = min(pt_est + pt_stag, 20)

    # 4. Voto Affidabilità & Semplicità (0 - 15 punti)
    non_verificato = _booleano(dati.get("idea_mercato_non_verificata"))
    pt_aff = 9 if non_verificato else 13
    if difetto:
        pt_aff -= 8
    if pezzi > 6:
        pt_aff -= 3
    if campione:
        pt_aff += 2
    pt_aff = min(max(pt_aff, 0), 15)

    totale = pt_dim + pt_eco + pt_tempismo + pt_aff
    if parola_ban:
        totale = 8

    totale = min(max(int(totale), 1), 99)

    # Scelta formato consigliato in base al prodotto reale
    if tipo_dim == "OGGETTO_AUTOESPLICATIVO":
        formato_consigliato = "VIDEO_POV_E_CAROSELLO_RIFATTO"
        etichetta_formato = "Video Breve 10s (Mani/Oggetto) + Carosello 4 Foto Rifatte"
    elif tipo_dim == "ESTETICO_COLORE":
        formato_consigliato = "CAROSELLO_FOTO_RIFATTE"
        etichetta_formato = "Carosello 4 Foto Estetiche Rifatte + Dettaglio Colori"
    else:
        formato_consigliato = "SOLO_CON_CAMPIONE_DAL_VIVO"
        etichetta_formato = "Richiedi il Campione Gratuito e filma la texture dal vivo (evita caroselli statici)"

    # Semaforo chiaro per l'utente
    if parola_ban:
        semaforo = "ROSSO"
        verdetto_breve = "Scarta — Categoria a rischio blocco TikTok Shop"
    elif tipo_dim == "RICHIEDE_PROVA_PELLE" and not ha_campione_fisico:
        semaforo = "GIALLO" if campione else "ROSSO"
        verdetto_breve = (
            "Metti in pausa — È un prodotto per il viso: funziona solo se richiedi il Campione Gratuito"
            if campione
            else "Sconsigliato ora — Crema/siero viso difficile da vendere senza provarlo dal vivo"
        )
    elif totale >= 68:
        semaforo = "VERDE"
        verdetto_breve = (
            "Consigliato — Ottimo per fare vendite veloci (si capisce subito senza test sulla pelle)"
            if fascia_economica == "ALTO_VOLUME_FACILE"
            else "Consigliato — Ottimo equilibrio tra facilità di vendita e guadagno"
        )
    elif totale >= 48:
        semaforo = "GIALLO"
        verdetto_breve = "Discreto — Buono per fare volume o testare, ma controlla se c'è un venditore che paga di più"
    else:
        semaforo = "ROSSO"
        verdetto_breve = "Poco conveniente — Margine basso o inserzione poco convincente"

    note_chiare: List[str] = [spiegazione_dim]
    if era_coupon_benvenuto:
        if prezzo_listino:
            stima_txt = (
                f"(guadagno stimato ~{comm_reale:.2f}€ a vendita)"
                if comm_reale is not None
                else "(verifica % commissione nella scheda app)"
            )
            note_chiare.append(
                f"Il prezzo {prezzo_visibile:.2f}€ sullo screenshot è uno sconto primo ordine: il prezzo normale è circa {prezzo_listino:.2f}€ {stima_txt}."
            )
        else:
            note_chiare.append(
                f"Il prezzo {prezzo_visibile:.2f}€ è un coupon nuovo cliente TikTok: sulle vendite normali il prezzo e la tua commissione in euro saranno più alti."
            )
    if campione and tipo_dim != "RICHIEDE_PROVA_PELLE":
        note_chiare.append("Ha il Campione Gratuito/Rimborsabile attivo: puoi richiederlo dalla scheda in app.")
    if difetto:
        note_chiare.append(f"Attenzione scheda venditore: {difetto}")

    return {
        "nome_prodotto": nome,
        "slug": _slug(nome),
        "venditore": venditore,
        "categoria": categoria,
        "prezzo_visibile_eur": round(prezzo_visibile, 2) if prezzo_visibile is not None else None,
        "prezzo_reale_eur": round(prezzo_reale, 2) if prezzo_reale is not None else None,
        "era_coupon_benvenuto": era_coupon_benvenuto,
        "commissione_eur": round(comm_reale, 2) if comm_reale is not None else None,
        "commissione_pct": round(comm_pct, 1) if comm_pct is not None else None,
        "vendite_per_100_eur": math.ceil(100.0 / comm_reale) if (comm_reale and comm_reale > 0) else None,
        "numero_pezzi": pezzi,
        "voto_estetica_1_10": estetica,
        "vendite_lette": vendite_lette,
        "views_video_top": views_video_top,
        "finestra_consegna": consegna or "Controlla data in app",
        "campione_disponibile": campione,
        "spedizione_gratuita": sped_gratis,
        "tipo_dimostrazione": tipo_dim,
        "fascia_economica": fascia_economica,
        "punteggio_profitto": totale,
        "dettaglio_punteggio": {
            "dimostrabilita_max40": pt_dim,
            "economico_max25": pt_eco,
            "tempismo_estetica_max20": pt_tempismo,
            "affidabilita_max15": pt_aff,
        },
        "semaforo": semaforo,
        "verdetto_breve": verdetto_breve,
        "formato_consigliato": formato_consigliato,
        "etichetta_formato": etichetta_formato,
        "note_strategiche": note_chiare,
        "variante_singola_bloccata_en": str(dati.get("variante_singola_bloccata_en") or "").strip(),
        "foto_aveva_bollini": _booleano(dati.get("foto_ha_grafiche_o_varianti")),
        "fase_calendario": contesto,
    }


def aggiungi_prodotto_multifoto(
    percorsi_immagini: List[Path],
    note_utente: str = "",
    dati_manuali: Optional[Dict[str, Any]] = None,
    data_rif: Optional[date] = None,
) -> Dict[str, Any]:
    """Unisce da 1 a 10 foto/screenshot dello stesso prodotto in un'unica Scheda Prodotto completa."""
    _assicura_storage_catalogo()
    immagini_valide = [Path(p) for p in (percorsi_immagini or []) if Path(p).exists()]
    dati_manuali = dati_manuali or {}

    if not immagini_valide and not dati_manuali.get("nome_prodotto"):
        raise ValueError("Carica almeno uno screenshot/foto oppure inserisci il nome del prodotto.")

    id_prod = "prod_" + uuid.uuid4().hex[:10]
    cartella_prod = CARTELLA_PRODOTTI_MEDIA / id_prod
    cartella_prod.mkdir(parents=True, exist_ok=True)

    foto_input = immagini_valide[:10]
    try:
        estratti: Dict[str, Any] = {}
        meta_ai: Dict[str, Any] = {}

        if foto_input:
            prompt = f"""Stai analizzando {len(foto_input)} immagini/screenshot caricati dall'utente che riguardano LO STESSO PRODOTTO su TikTok Shop Italia (possono includere la parte alta della pagina, altre foto più pulite della galleria scorrendo a destra, prezzi/commissioni, recensioni o i video correlati con le visualizzazioni).
Note aggiuntive dell'utente: "{note_utente or 'nessuna'}".

REGOLA ASSOLUTA: leggi SOLO ciò che è realmente visibile nelle immagini. Se un dato non compare in nessuna immagine, metti null. Non inventare numeri.

Compiti fondamentali:
1. Scegli `indice_foto_migliore` (da 0 a {len(foto_input) - 1}): l'immagine dove l'oggetto fisico si vede nel modo più PULITO, grande e con meno scritte/bollini promozionali sopra.
2. Indica `foto_migliore_e_screenshot_app`: true SOLO se l'immagine a `indice_foto_migliore` è uno screenshot intero del telefono con barra stato/prezzi/pulsanti TikTok Shop; false se è già una foto piena del prodotto senza interfaccia app.
3. Controlla se il prezzo grande è un'offerta benvenuto primo ordine (es. 0,70€ con accanto un prezzo barrato tipo 6,99€): in quel caso metti 0.70 in `prezzo_visibile_eur` e 6.99 in `prezzo_listino_eur`.
4. Classifica `tipo_dimostrazione` in uno solo tra:
   - "OGGETTO_AUTOESPLICATIVO" (scaldamani, spazzola, specchio, lampada, organizer, borsa, sciarpa, accessorio casa/scrivania, idea regalo solida che si capisce subito guardandola)
   - "ESTETICO_COLORE" (palette ombretti, set labbra, cofanetto regalo estetico, gioiello)
   - "RICHIEDE_PROVA_PELLE" (crema viso, siero liquido, fondotinta, mascara, prodotto che nessuno compra senza vederlo spalmato su pelle vera)
5. Scrivi `variante_singola_bloccata_en` (20-35 parole in inglese preciso): descrivi SOLO L'OGGETTO FISICO ISOLATO (forma, materiale, colore preciso, eventuale ricamo/scritta reale presente sull'oggetto). NON descrivere MAI lo sfondo, coperte, tavoli, mani o bollini grafici presenti nella foto sorgente!

Restituisci ESCLUSIVAMENTE questo JSON:
{{
  "nome_prodotto": "titolo reale del prodotto",
  "venditore": "nome negozio/brand o stringa vuota",
  "categoria": "Accessori & Cozy | Beauty Tools | Casa & Scrivania | Moda & Borse | Makeup | Skincare Viso",
  "prezzo_visibile_eur": numero o null,
  "prezzo_listino_eur": numero (prezzo barrato/normale se visibile) o null,
  "commissione_eur": numero da 'Guadagna X €' o null,
  "commissione_pct": numero % se visibile o null,
  "numero_pezzi": intero realistico di pezzi inclusi in 1 acquisto,
  "vendite_lette": "es. '1.240 venduti' se visibile altrimenti ''",
  "views_video_top": "es. 'video top 85K e 32K views' se visibile altrimenti ''",
  "finestra_consegna": "es. '18 - 22 dic' se visibile altrimenti ''",
  "campione_disponibile": true/false,
  "spedizione_gratuita": true/false,
  "voto_estetica_1_10": numero 1-10,
  "tipo_dimostrazione": "OGGETTO_AUTOESPLICATIVO | ESTETICO_COLORE | RICHIEDE_PROVA_PELLE",
  "indice_foto_migliore": intero da 0 a {len(foto_input) - 1},
  "foto_migliore_e_screenshot_app": true/false,
  "foto_ha_grafiche_o_varianti": true se anche la foto migliore contiene bollini/scritte promozionali o più varianti affiancate, altrimenti false,
  "difetto_o_trappola": "stringa vuota se ok, altrimenti es. 'mostra 6 pezzi ma ne spedisce 1'",
  "variante_singola_bloccata_en": "exact English physical description of ONLY ONE isolated physical object (no background, no blanket, no desk, no hands)..."
}}"""
            estratti, meta_ai = chiama_gemini_json(
                prompt=prompt,
                percorsi_immagini=foto_input,
                temperatura=0.15,
                timeout_sec=40,
            )

        # Sovrascrivi con eventuali dati espliciti inseriti dall'utente
        for k, v in dati_manuali.items():
            if v not in (None, ""):
                estratti[k] = v

        valutato = calcola_punteggio_e_strategia(
            estratti,
            ha_campione_fisico=bool(dati_manuali.get("ha_campione_fisico", False)),
            data_rif=data_rif,
        )

        # Salva SOLO la singola foto migliore come riferimento_principale.jpg (zero copie sorgente_01..10 su disco!)
        percorso_rif = ""
        if foto_input:
            idx_best = int(_numero(estratti.get("indice_foto_migliore")) or 0)
            idx_best = min(max(idx_best, 0), len(foto_input) - 1)
            e_shot = estratti.get("foto_migliore_e_screenshot_app")
            e_shot_bool = _booleano(e_shot) if e_shot is not None else None
            dest_rif = cartella_prod / "riferimento_principale.jpg"
            ritagliata = ritaglia_foto_prodotto(foto_input[idx_best], dest_rif, e_screenshot_app=e_shot_bool)
            if ritagliata and ritagliata.exists():
                percorso_rif = str(ritagliata.resolve())
        else:
            idx_best = 0
            shutil.rmtree(cartella_prod, ignore_errors=True)
        percorsi_galleria = [percorso_rif] if percorso_rif else []
    except Exception:
        shutil.rmtree(cartella_prod, ignore_errors=True)
        raise

    record: Dict[str, Any] = {
        "id_prodotto": id_prod,
        "creato_il": datetime.now().isoformat(timespec="seconds"),
        "origine": "CARICATO_UTENTE",
        "note_utente": note_utente,
        "galleria_immagini": percorsi_galleria,
        "indice_foto_riferimento": idx_best,
        "percorso_foto_riferimento": percorso_rif,
        "modello_analisi": meta_ai.get("modello_usato", ""),
        "durata_analisi_sec": meta_ai.get("durata_sec", 0),
        **valutato,
        "piano_creativo": None,
        "risultati_tiktok": [],
    }

    catalogo = carica_catalogo()
    catalogo.insert(0, record)
    salva_catalogo(catalogo)
    return record


def cambia_foto_riferimento(id_prodotto: str, nuovo_indice: int) -> Dict[str, Any]:
    """Permette all'utente di scegliere con 1 click un'altra foto della galleria come riferimento pulito."""
    prod = ottieni_prodotto(id_prodotto)
    if not prod:
        raise ValueError("Prodotto non trovato.")
    galleria = prod.get("galleria_immagini") or []
    if not (0 <= nuovo_indice < len(galleria)):
        raise ValueError("Indice immagine non valido.")

    src = Path(galleria[nuovo_indice])
    dest_rif = CARTELLA_PRODOTTI_MEDIA / id_prodotto / "riferimento_principale.jpg"
    ritaglia_foto_prodotto(src, dest_rif, e_screenshot_app=None)

    aggiornato = aggiorna_prodotto(
        id_prodotto,
        {
            "indice_foto_riferimento": nuovo_indice,
            "percorso_foto_riferimento": str(dest_rif.resolve()) if dest_rif.exists() else str(src.resolve()),
        },
    )
    return aggiornato or prod


def allega_foto_a_prodotto(id_prodotto: str, percorsi_immagini: List[Path]) -> Dict[str, Any]:
    """Imposta o sostituisce la singola foto riferimento pulita del prodotto (zero accumulo di file sorgente)."""
    prod = ottieni_prodotto(id_prodotto)
    if not prod:
        raise ValueError("Prodotto non trovato.")
    valide = [Path(p) for p in (percorsi_immagini or []) if Path(p).exists()]
    if not valide:
        raise ValueError("Nessuna immagine valida ricevuta.")

    cartella_prod = CARTELLA_PRODOTTI_MEDIA / id_prodotto
    cartella_prod.mkdir(parents=True, exist_ok=True)
    dest_rif = cartella_prod / "riferimento_principale.jpg"
    ritaglia_foto_prodotto(valide[0], dest_rif, e_screenshot_app=None)
    percorso_str = str(dest_rif.resolve())

    aggiornato = aggiorna_prodotto(
        id_prodotto,
        {
            "origine": "CARICATO_UTENTE",
            "indice_foto_riferimento": 0,
            "galleria_immagini": [percorso_str],
            "percorso_foto_riferimento": percorso_str,
        },
    )
    return aggiornato or prod


def importa_lista_classifica_da_screenshot(
    percorsi_immagini: List[Path],
    data_rif: Optional[date] = None,
) -> List[Dict[str, Any]]:
    """Estrae un intero elenco di 2-8 prodotti da screenshot di una lista Marketplace o Creative Center."""
    immagini = [Path(p) for p in percorsi_immagini if Path(p).exists()][:4]
    if not immagini:
        raise ValueError("Carica almeno uno screenshot della lista prodotti.")

    prompt = """Queste immagini mostrano una LISTA o GRIGLIA di più prodotti (es. Marketplace TikTok Shop Italia o TikTok Creative Center).
Estrai tutti i prodotti chiaramente leggibili (fino a 8 prodotti). Leggi SOLO i dati realmente visibili (se la commissione o il prezzo non si vede per una card, metti null).
Per ogni prodotto classifica `tipo_dimostrazione` tra:
- "OGGETTO_AUTOESPLICATIVO" (oggetto solido/accessorio/casa/beauty-tool/regalo che non va spalmato sulla pelle)
- "ESTETICO_COLORE" (makeup colori/cofanetto/profumo)
- "RICHIEDE_PROVA_PELLE" (crema/siero/fondotinta liquido viso)

Restituisci JSON con chiave "prodotti_estratti": lista di oggetti con chiavi:
nome_prodotto, venditore, categoria, prezzo_visibile_eur, prezzo_listino_eur, commissione_eur, commissione_pct, vendite_lette, voto_estetica_1_10, tipo_dimostrazione, variante_singola_bloccata_en (breve descrizione inglese dell'oggetto visibile nella miniatura)."""

    ris, meta = chiama_gemini_json(prompt, percorsi_immagini=immagini, temperatura=0.15, timeout_sec=45)
    lista_raw = ris.get("prodotti_estratti") or []
    creati: List[Dict[str, Any]] = []
    catalogo = carica_catalogo()

    for voce in lista_raw[:8]:
        if not isinstance(voce, dict) or not str(voce.get("nome_prodotto") or "").strip():
            continue
        valutato = calcola_punteggio_e_strategia(voce, data_rif=data_rif)
        id_prod = "prod_" + uuid.uuid4().hex[:10]
        rec = {
            "id_prodotto": id_prod,
            "creato_il": datetime.now().isoformat(timespec="seconds"),
            "origine": "LISTA_SCREENSHOT",
            "note_utente": "Estratto da screenshot classifica",
            "galleria_immagini": [],
            "indice_foto_riferimento": 0,
            "percorso_foto_riferimento": "",
            "modello_analisi": meta.get("modello_usato", ""),
            "durata_analisi_sec": meta.get("durata_sec", 0),
            **valutato,
            "piano_creativo": None,
            "risultati_tiktok": [],
        }
        catalogo.insert(0, rec)
        creati.append(rec)

    salva_catalogo(catalogo)
    return creati


def _raccogli_segnali_web_italia_gratis(timeout_sec: int = 5) -> Tuple[List[str], List[Dict[str, str]]]:
    """Raccoglie trend e notizie shopping/regali reali in Italia da feed RSS pubblici gratuiti (0 quota API)."""
    titoli: List[str] = []
    fonti: List[Dict[str, str]] = []
    feed_urls = [
        "https://news.google.com/rss/search?q=TikTok+Shop+Italia+prodotti+OR+virali&hl=it&gl=IT&ceid=IT:it",
        "https://news.google.com/rss/search?q=idee+regalo+accessori+casa+beauty+Italia&hl=it&gl=IT&ceid=IT:it",
        "https://trends.google.com/trending/rss?geo=IT",
    ]
    headers = {"User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 14_0) AppleWebKit/537.36"}
    for u in feed_urls:
        try:
            req = urllib.request.Request(u, headers=headers, method="GET")
            with urllib.request.urlopen(req, timeout=timeout_sec, context=contesto_ssl()) as resp:
                raw_xml = resp.read()
            root = ET.fromstring(raw_xml)
            for item in root.findall(".//item")[:6]:
                t_el = item.find("title")
                l_el = item.find("link")
                t = (t_el.text or "").strip() if t_el is not None else ""
                lnk = (l_el.text or "").strip() if l_el is not None else ""
                if t and t not in titoli:
                    titoli.append(t)
                    if lnk and len(fonti) < 6:
                        fonti.append({"titolo": t[:70], "url": lnk})
        except Exception:
            continue
    return titoli, fonti


def cerca_opportunita_mercato_italia(
    quanti: int = 4,
    aggiungi_al_catalogo: bool = True,
    data_rif: Optional[date] = None,
) -> Dict[str, Any]:
    """Individua prodotti solidi ad alta conversione in Italia combinando feed web live gratuiti + analisi Gemini (0 quota Grounding)."""
    contesto = fase_calendario(data_rif)
    esistenti = [p.get("nome_prodotto", "") for p in carica_catalogo()[:25]]
    lezioni = carica_lezioni_conversione()[-5:]
    segnali_live, fonti_live = _raccogli_segnali_web_italia_gratis(timeout_sec=5)

    prompt = f"""Sei un analista senior di TikTok Shop Italia ({contesto['data_iso']}, {contesto['titolo']}).
Individua {quanti} tipologie di prodotto REALI, specifiche e molto vendute in questo momento nel Marketplace TikTok Shop Italia per un pubblico composto al 76% da donne italiane 18-34 anni (più acquirenti regali/casa).
Segnali e notizie live dall'Italia letti ora sul web: {segnali_live[:14] if segnali_live else 'usa i trend stagionali reali del mercato italiano di questo mese'}.

REGOLE DI SELEZIONE MERCATO:
1. Scegli SOLO OGGETTI SOLIDI AUTO-ESPLICATIVI che si capiscono in 2 secondi in foto/video (Beauty & Hair Tools non liquidi come spazzole termiche/bigodini seta/specchi LED/organizer trucco, Accessori Cozy & Scrivania/Casa inverno come scaldamani/lampade/tazze termiche, Accessori Moda/Regalo donna senza taglia S/M/L come borse/portagioie/sciarpe). EVITA creme, sieri e liquidi da spalmare sul viso!
2. Fascia scontrino d'impulso italiano: 12€ - 32€ (1-2 pezzi semplici).
3. Non ripetere questi prodotti già presenti nel catalogo utente: {esistenti}.
{f"4. Tieni conto di questi risultati reali passati del profilo: {lezioni}" if lezioni else ""}

Restituisci ESCLUSIVAMENTE questo JSON con chiave "opportunita": lista di {quanti} oggetti con:
- nome_prodotto (nome chiaro del prodotto come si trova su TikTok Shop Italia, senza inventare marchi inesistenti)
- categoria ("Beauty Tools" | "Accessori & Cozy" | "Casa & Scrivania" | "Moda & Regali")
- fascia_prezzo_reale_eur (prezzo medio tipico in euro su TikTok Shop Italia, es. 19.90)
- perché_vende_ora_in_italia (1 frase concreta sul problema pratico o desiderio che risolve ora)
- parole_ricerca_marketplace (2-3 parole semplici in italiano da cercare nel Marketplace TikTok Shop sull'iPhone)
- variante_singola_bloccata_en (descrizione fisica inglese di 25 parole dell'oggetto)"""

    # Usa usa_ricerca_google=False perché il piano gratuito Google AI Studio blocca con HTTP 429 il tool google_search a pagamento
    ris, meta = chiama_gemini_json(prompt, temperatura=0.3, timeout_sec=35, usa_ricerca_google=False)
    opp_raw = ris.get("opportunita") or []
    nuovi_records: List[Dict[str, Any]] = []
    catalogo = carica_catalogo()
    fonti_finali = fonti_live or (meta.get("fonti_web") or [])

    for op in opp_raw[:quanti]:
        if not isinstance(op, dict) or not str(op.get("nome_prodotto") or "").strip():
            continue
        prezzo_stima = _numero(op.get("fascia_prezzo_reale_eur"))
        dati_val = {
            "nome_prodotto": op["nome_prodotto"],
            "categoria": op.get("categoria") or "Beauty Tools",
            "prezzo_visibile_eur": prezzo_stima,
            "commissione_pct": None,
            "numero_pezzi": 1,
            "voto_estetica_1_10": 7.8,
            "tipo_dimostrazione": "OGGETTO_AUTOESPLICATIVO",
            "idea_mercato_non_verificata": True,
            "variante_singola_bloccata_en": op.get("variante_singola_bloccata_en") or "",
        }
        valutato = calcola_punteggio_e_strategia(dati_val, data_rif=data_rif)
        id_prod = "mkt_" + uuid.uuid4().hex[:10]
        kw_raw = op.get("parole_ricerca_marketplace")
        if isinstance(kw_raw, list):
            kw_clean = ", ".join(str(x).strip() for x in kw_raw if str(x).strip())
        else:
            kw_clean = str(kw_raw or op["nome_prodotto"]).strip()
        rec = {
            "id_prodotto": id_prod,
            "creato_il": datetime.now().isoformat(timespec="seconds"),
            "origine": "MERCATO_WEB_LIVE",
            "note_utente": str(op.get("perché_vende_ora_in_italia") or ""),
            "parole_ricerca_marketplace": kw_clean or op["nome_prodotto"],
            "fonti_web": fonti_finali[:4],
            "galleria_immagini": [],
            "indice_foto_riferimento": 0,
            "percorso_foto_riferimento": "",
            "modello_analisi": meta.get("modello_usato", ""),
            "durata_analisi_sec": meta.get("durata_sec", 0),
            **valutato,
            "piano_creativo": None,
            "risultati_tiktok": [],
        }
        nuovi_records.append(rec)
        if aggiungi_al_catalogo:
            catalogo.insert(0, rec)

    if aggiungi_al_catalogo and nuovi_records:
        salva_catalogo(catalogo)

    return {
        "trovati": nuovi_records,
        "fonti_web": fonti_finali,
        "segnali_letti": len(segnali_live),
        "modello_usato": meta.get("modello_usato", ""),
        "durata_sec": meta.get("durata_sec", 0),
    }


def ottieni_classifica_prodotti() -> Dict[str, Any]:
    """Restituisce l'intero catalogo ordinato per punteggio profitto (dando priorità ai prodotti reali verificati dall'utente)."""
    prodotti = carica_catalogo()
    ordinati = sorted(
        prodotti,
        key=lambda x: (
            1 if x.get("origine") != "MERCATO_WEB_LIVE" else 0,
            int(x.get("punteggio_profitto") or 0),
        ),
        reverse=True,
    )

    consigliato = ordinati[0] if ordinati else None
    consiglio_testo = ""
    if consigliato:
        nome = consigliato["nome_prodotto"]
        pt = consigliato["punteggio_profitto"]
        if len(ordinati) > 1:
            secondo = ordinati[1]
            consiglio_testo = (
                f"Il prodotto migliore su cui puntare oggi è '{nome}' (Punteggio {pt}/100), "
                f"superiore a '{secondo['nome_prodotto']}' ({secondo['punteggio_profitto']}/100): "
                f"{consigliato['verdetto_breve'].lower()}. Formato ideale: {consigliato['etichetta_formato']}."
            )
        else:
            consiglio_testo = (
                f"Prodotto analizzato: '{nome}' (Punteggio {pt}/100) — {consigliato['verdetto_breve']}. "
                f"Formato ideale: {consigliato['etichetta_formato']}."
            )

    return {
        "totale": len(ordinati),
        "vincitore": consigliato,
        "consiglio_diretto": consiglio_testo,
        "prodotti_ordinati": ordinati,
    }
