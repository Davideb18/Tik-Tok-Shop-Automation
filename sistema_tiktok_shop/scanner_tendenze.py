"""Scanner Giornaliero Tendenze Beauty & Regali per TikTok Shop Italia.

Combina:
1. Segnali web live pubblici (se la rete è attiva, timeout rapido 5s così non rallenta mai).
2. Selezione AI stagionale tramite Gemini filtrata contro `memoria/storico_prodotti.json`
   (esclude automaticamente prodotti già proposti nei giorni scorsi).
3. Catalogo curato italiano di emergenza (prodotti 1-3 pezzi ad alta conversione 11-26€)
   per funzionamento istantaneo anche offline.
"""

from __future__ import annotations

from datetime import date
import logging
import re
import urllib.request
from typing import Any, Dict, List, Optional

from sistema_tiktok_shop.configurazione import (
    _contesto_ssl,
    calcola_contesto_stagionale,
    chiama_gemini_json,
)
from sistema_tiktok_shop.generatore_prompt import genera_pacchetto_completo
from sistema_tiktok_shop.memoria_prodotti import carica_storico, prodotto_gia_usato
from sistema_tiktok_shop.valutatore_prodotto import valuta_prodotto_manuale

logger = logging.getLogger("sistema_tiktok_shop")

# Catalogo italiano verificato (tutti prodotti 1-3 pezzi facili da cercare nel Marketplace TikTok Shop Italia)
CATALOGO_CURATO_ITALIA: List[Dict[str, Any]] = [
    {
        "nome_prodotto": "Maschera Notte Labbra Idratante Rimpolpante al Berry Glow",
        "categoria": "Skincare",
        "prezzo_eur": 14.90,
        "commissione_pct": 18.0,
        "numero_pezzi": 1,
        "descrizione_breve": (
            "a sleek glossy rose-pink glass lip sleeping mask jar with a minimalist cream cap and tiny applicator spatula"
        ),
        "query_marketplace_tiktok": "maschera labbra notte idratante",
    },
    {
        "nome_prodotto": "Siero Viso Coreano Idratante Effetto Glass Skin Acido Ialuronico",
        "categoria": "Skincare",
        "prezzo_eur": 18.50,
        "commissione_pct": 20.0,
        "numero_pezzi": 1,
        "descrizione_breve": (
            "a minimalist frosted translucent glass dropper serum bottle with silver pipette cap and clean modern Korean typography"
        ),
        "query_marketplace_tiktok": "siero coreano glass skin",
    },
    {
        "nome_prodotto": "Olio Capelli Illuminante Anti-Crespo Setificante Inverno",
        "categoria": "Haircare",
        "prezzo_eur": 16.90,
        "commissione_pct": 17.0,
        "numero_pezzi": 1,
        "descrizione_breve": (
            "an elegant warm amber glass hair oil pump bottle with golden liquid visible inside and minimalist cream label"
        ),
        "query_marketplace_tiktok": "olio capelli illuminante anticrespo",
    },
    {
        "nome_prodotto": "Spazzola Termica Lisciante Volumizzante Piega Veloce 5 Minuti",
        "categoria": "Haircare",
        "prezzo_eur": 24.90,
        "commissione_pct": 16.0,
        "numero_pezzi": 1,
        "descrizione_breve": (
            "a sleek matte pearl-champagne heated blowout styling brush with rose-gold accents and smooth ceramic bristles"
        ),
        "query_marketplace_tiktok": "spazzola termica volumizzante capelli",
    },
    {
        "nome_prodotto": "Cofanetto Duo Lip Oil Illuminante & Matita Labbra Nude Rosato",
        "categoria": "Makeup",
        "prezzo_eur": 15.90,
        "commissione_pct": 19.0,
        "numero_pezzi": 2,
        "descrizione_breve": (
            "a chic two-piece nude-rose lip kit featuring a clear square tube tinted lip oil and matching slim satin lip liner"
        ),
        "query_marketplace_tiktok": "set lip oil matita labbra",
    },
    {
        "nome_prodotto": "Illuminante Liquido Corpo e Viso Champagne Glow Feste",
        "categoria": "Makeup",
        "prezzo_eur": 17.50,
        "commissione_pct": 18.0,
        "numero_pezzi": 1,
        "descrizione_breve": (
            "a luminous pearl glass highlighter bottle with champagne-gold shimmer lotion and rose-gold pump top"
        ),
        "query_marketplace_tiktok": "illuminante liquido champagne viso corpo",
    },
    {
        "nome_prodotto": "Crema Barriera Idratante Ricca Ceramidi Pelle Secca Freddo",
        "categoria": "Skincare",
        "prezzo_eur": 19.90,
        "commissione_pct": 18.0,
        "numero_pezzi": 1,
        "descrizione_breve": (
            "a clean minimalist ivory matte tube of barrier repair ceramide moisturizer with pastel beige cap"
        ),
        "query_marketplace_tiktok": "crema barriera ceramidi viso",
    },
    {
        "nome_prodotto": "Set Fascia Skincare Peluche Beige + Massaggiatore Viso Gua Sha Quarzo",
        "categoria": "Accessori Beauty",
        "prezzo_eur": 13.90,
        "commissione_pct": 20.0,
        "numero_pezzi": 2,
        "descrizione_breve": (
            "a soft taupe plush bow skincare headband paired with a smooth pale pink rose-quartz gua sha stone"
        ),
        "query_marketplace_tiktok": "gua sha quarzo rosa set skincare",
    },
]


def raccogli_segnali_web_italia(timeout_sec: int = 5) -> List[str]:
    """Prova a raccogliere titoli beauty in salita in Italia da pagine pubbliche leggere (senza bloccare se offline)."""
    segnali: List[str] = []
    urls = [
        "https://trends.google.com/trending/rss?geo=IT",
    ]
    headers = {"User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 14_0) AppleWebKit/537.36"}
    for u in urls:
        try:
            req = urllib.request.Request(u, headers=headers, method="GET")
            with urllib.request.urlopen(req, timeout=timeout_sec, context=_contesto_ssl()) as resp:
                xml_txt = resp.read().decode("utf-8", errors="ignore")
            titoli = re.findall(r"<title>([^<]{3,80})</title>", xml_txt)
            for t in titoli[1:12]:
                pulito = t.strip()
                if pulito and "Daily Search Trends" not in pulito:
                    segnali.append(pulito)
        except Exception:
            continue
    return segnali


def scansiona_opportunita_giornaliere(
    quanti: int = 2,
    genera_pacchetti: bool = True,
    data_rif: Optional[date] = None,
) -> Dict[str, Any]:
    """Individua `quanti` nuovi prodotti ad alta conversione per oggi ed elabora i relativi pacchetti prompt."""
    quanti = min(max(int(quanti), 1), 5)
    contesto = calcola_contesto_stagionale(data_rif)
    storico = carica_storico()
    gia_visti = [v.get("nome_prodotto", "") for v in storico.get("prodotti_valutati", [])[-40:]]
    segnali_web = raccogli_segnali_web_italia(timeout_sec=4)

    candidati_grezzi: List[Dict[str, Any]] = []

    prompt_ricerca = (
        f"Sei un analista senior di TikTok Shop Italia specializzato in Beauty, Skincare, Haircare e Idee Regalo "
        f"per donne italiane 18-34 anni (data: {contesto['data_iso']}, fase: {contesto['etichetta']}).\n"
        f"Angolo stagionale attivo: {contesto['angolo_copy']}.\n"
        f"Prodotti GIÀ USATI da NON ripetere assolutamente: {gia_visti}.\n"
        f"Eventuali trend generici Italia di oggi: {segnali_web[:8]}.\n"
        f"Proponi {quanti + 1} tipologie di prodotto specifiche, realistiche e facilissime da trovare oggi nel "
        "Marketplace Affiliati TikTok Shop Italia con questi vincoli ferrei:\n"
        "- Prezzo tra 12€ e 27€ (acquisto d'impulso immediato);\n"
        "- Commissione affiliato tipica 15% - 22%;\n"
        "- Forma fisica semplice da 1 o 2 pezzi (flacone, vasetto, spazzola termica, duo labbra, olio illuminante) "
        "così Nano Banana 3 e Veo lo mantengono identico senza deformazioni;\n"
        "- Indica anche la query di 3-4 parole esatte da digitare nella barra di ricerca del Marketplace TikTok Shop sull'iPhone.\n"
        "Restituisci JSON con chiave 'prodotti' contenente una lista di oggetti con chiavi: "
        "nome_prodotto, categoria, prezzo_eur, commissione_pct, numero_pezzi, query_marketplace_tiktok, descrizione_breve (in inglese fisico 20 parole)."
    )

    ris_ai = chiama_gemini_json(prompt_ricerca, temperatura=0.55, timeout_sec=18)
    if isinstance(ris_ai, dict) and isinstance(ris_ai.get("prodotti"), list):
        for elem in ris_ai["prodotti"]:
            if isinstance(elem, dict) and elem.get("nome_prodotto"):
                candidati_grezzi.append(elem)

    # Aggiungi catalogo curato come riserva garantita
    candidati_grezzi.extend(CATALOGO_CURATO_ITALIA)

    selezionati: List[Dict[str, Any]] = []
    pacchetti_creati: List[Dict[str, Any]] = []

    for cand in candidati_grezzi:
        if len(selezionati) >= quanti:
            break
        nome = str(cand.get("nome_prodotto") or "").strip()
        if not nome or prodotto_gia_usato(nome):
            continue
        if any(nome.lower() == s["nome_prodotto"].lower() for s in selezionati):
            continue

        valutazione = valuta_prodotto_manuale(
            nome_prodotto=nome,
            prezzo_eur=float(cand.get("prezzo_eur") or 17.90),
            commissione_pct=float(cand.get("commissione_pct") or 18.0),
            categoria=str(cand.get("categoria") or "Skincare"),
            numero_pezzi=int(cand.get("numero_pezzi") or 1),
            descrizione_breve=str(cand.get("descrizione_breve") or ""),
            data_rif=data_rif,
        )
        valutazione["query_marketplace_tiktok"] = str(
            cand.get("query_marketplace_tiktok") or nome[:32].lower()
        )
        if not valutazione["approvato"]:
            continue

        selezionati.append(valutazione)
        if genera_pacchetti:
            pacchetto = genera_pacchetto_completo(
                valutazione=valutazione,
                salva_su_disco=True,
                data_rif=data_rif,
            )
            pacchetti_creati.append(pacchetto)

    return {
        "data_scansione": contesto["data_iso"],
        "fase_stagionale": contesto,
        "segnali_web_letti": len(segnali_web),
        "prodotti_trovati": len(selezionati),
        "valutazioni": selezionati,
        "pacchetti": pacchetti_creati,
    }
