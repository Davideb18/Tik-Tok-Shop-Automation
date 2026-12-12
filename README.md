# TikTok Shop Italia — Automazione Ricerca & Prompt (Nano Banana 3 + Google Flow)

Sistema snello in italiano, **zero dipendenze esterne** (avvio `< 0.1s` su macOS nativo, nessun `.venv` o `npm` richiesto), progettato per il profilo TikTok da 1.154+ follower (**76% donne italiane 18-34 anni**).

## Avvio Immediato (1 Comando)

```bash
./avvia_pannello_tiktok.sh
```
Apri nel browser: **`http://127.0.0.1:8080`**

- **Incolla Screenshot (`Cmd+V`)**: fai uno screenshot della scheda prodotto su *Duplicazione iPhone* e premi `Cmd+V` nel pannello -> ritaglia da solo la foto pulita del prodotto, valuta estetica + margini + consegna (Natale / Capodanno / Inverno) e genera i prompt pronti per **Nano Banana 3** (Carosello 5 slide) e **Google Flow Veo** (Video 10s con micro-movimento anti-artefatti).
- **Scanner Giornaliero**: trova ogni giorno 2-3 prodotti freschi (12-27€, 1-2 pezzi) senza mai ripetere prodotti o archetipi già presenti in `memoria/storico_prodotti.json`.

## Comandi Rapidi da Terminale

```bash
# Stato calendario stagionale, API e memoria
python3 -m sistema_tiktok_shop.cli stato

# Scansione giornaliera automatica (salva in pacchetti_giornalieri/)
python3 -m sistema_tiktok_shop.cli scansione-giornaliera --quanti 2

# Analisi diretta di uno screenshot iPhone + ritaglio foto pulita
python3 -m sistema_tiktok_shop.cli analizza-screenshot "/percorso/screenshot.jpg"

# Test automatici completi
python3 -m unittest sistema_tiktok_shop.test_sistema -v
```

## Mappa File Principali (Nomi in Italiano)
- `STATO_AVANZAMENTO.md`: checkpoint sempre aggiornato per riprendere il lavoro senza sprecare crediti.
- `.agents/skills/tiktok-shop-italia/SKILL.md`: skill Antigravity (integra `Creatify-AI` SLCT, `tiktok-slideshow-skill` e `vargHQ`).
- `sistema_tiktok_shop/`: motore completo in italiano (`configurazione.py`, `memoria_prodotti.py`, `ritaglio_immagini.py`, `valutatore_prodotto.py`, `generatore_prompt.py`, `scanner_tendenze.py`, `notifiche_telegram.py`, `server_pannello.py`, `interfaccia_pannello.html`, `cli.py`).
- `memoria/`: `avatar_ufficiale.json` (Sofia, creator beauty italiana 24 anni) e `storico_prodotti.json`.
- `pacchetti_giornalieri/`: output `.md` pronti e foto prodotto ritagliate.
- `backend/` e `frontend/`: codice legacy archiviato per futuri sviluppi sull'app `GlowRay`.
