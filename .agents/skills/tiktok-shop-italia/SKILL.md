---
name: tiktok-shop-italia
description: >-
  Sistema operativo per TikTok Shop Italia (nicchia Beauty, Skincare, Haircare e Idee Regalo
  per donne italiane 18-34 anni). Usa questa skill ogni volta che devi cercare prodotti virali
  in Italia, valutare uno screenshot del Marketplace TikTok Shop, o generare pacchetti pronti
  copia-incolla per Nano Banana 3 (Caroselli Photo Mode) e Google Flow Veo (Video realistici
  con micro-movimenti), evitando artefatti AI e violazioni TikTok Shop.
---

# Skill Operativa: TikTok Shop Italia (Nano Banana 3 + Google Flow)

Questa skill integra e adatta al mercato italiano i framework open-source `Creatify-AI/ai-ad-prompt-guide` (SLCT + prevenzione allucinazioni), `tomoyaf/tiktok-slideshow-skill` (struttura caroselli virali) e `vargHQ/skills` (archetipi e-commerce).

## 1. Contesto Account & Regole Fisse
- **Account**: profilo esistente da 1.154+ follower (app abbronzatura GlowRay). **Non eliminare mai i vecchi video.**
- **Pubblico reale**: 76% donne, 74% tra 18 e 34 anni (nuovi follower concentrati 25-34), 50% Italia.
- **Obiettivo geografico**: scrivere **100% in italiano naturale** (testi a schermo, caption, riferimenti locali) per portare la distribuzione Italia dal 50% a oltre l'85% (il Carrello Arancione TikTok Shop Italia è visibile solo in Italia).
- **Avatar fisso**: leggi sempre `memoria/avatar_ufficiale.json` per mantenere lo stesso volto ricorrente (`Sofia`) su tutti i prompt.
- **Anti-duplicati**: leggi e aggiorna sempre `memoria/storico_prodotti.json` (o usa `python3 -m sistema_tiktok_shop.cli`) per ruotare l'archetipo creativo ed evitare prodotti o hook ripetuti.

## 2. Filtro Selezione Prodotti (Valutazione Estetica & Margini)
Un prodotto è **APPROVATO** solo se rispetta:
1. **Fascia d'impulso italiana**: prezzo finale **10€ - 28€** (eccezione: 4€ - 9,99€ solo come "prodotto esca" di brand famosi per sbloccare le prime vendite del Pilot Program).
2. **Commissione sana**: guadagno netto **>= 2,00€ a vendita** (o >= 15%), salvo prodotto esca di brand noto con spedizione gratuita o Campione Gratuito.
3. **Semplicità visiva per AI (1-3 pezzi)**: flacone siero, crema, palette singola, olio capelli, spazzola termica, borsa, cofanetto 2-3 pezzi.
   - *Se il prodotto ha > 5 pezzi (es. set 54 pennelli)*: **VIETATO** far rigenerare il set all'AI. Usa le **foto reali ritagliate** nelle slide prodotto e usa Nano Banana 3 solo per le slide di hook/atmosfera.
4. **Calendario spedizioni reale**:
   - **1 - 16 Dicembre**: verifica consegna stimata entro il **22-23 Dicembre** per angolo Regalo di Natale.
   - **17 - 30 Dicembre**: vietato promettere arrivo entro Natale; usa angolo **Capodanno / Party Glam / Auto-regalo delle feste**.
   - **Gennaio - Febbraio**: usa angolo **Winter Glow / Riparazione pelle e capelli dal freddo**.
5. **Estetica alta**: packaging curato ("clean girl", minimal, colori caldi/pastello/oro). Scarta foto stile bazar generico o inserzioni ambigue ("1 pezzo" con foto da 6 pezzi).

## 3. Regole di Realismo Prompt (Nano Banana 3 & Google Flow Veo)
Consulta sempre [regole_realismo_slct.md](./riferimenti/regole_realismo_slct.md) e [archetipi_caroselli_italia.md](./riferimenti/archetipi_caroselli_italia.md):
1. **Ordine SLCT obbligatorio** (in inglese per massima resa su Google Flow): `Subject:` -> `Lighting:` -> `Camera:` -> `Technical:`.
2. **Solo formulazione positiva**: non scrivere mai negazioni (`no blurry hands`, `no text`, `no distortion`), che attivano allucinazioni nei modelli video. Descrivi lo stato fisico desiderato (`anatomically natural relaxed five-finger grip`, `clean unobstructed frame`, `crisp original packaging typography`).
3. **Caroselli prima dei video complessi**: genera sempre **1 Carosello da 5 slide** (3 prompt Nano Banana 3 + 2 slide con foto reale del prodotto) + **1 Video breve da 8-12s** (partendo dall'immagine validata di Nano Banana 3 con **soli micro-movimenti**: leggera inclinazione del prodotto alla luce, battito di ciglia e sorriso naturale, o lento push-in sul prodotto appoggiato). **Vietate azioni motorie fini** (usare pennelli sugli occhi, aprire cerniere, versare liquidi).

## 4. Comandi Rapidi del Sistema Locale
- **Analizzare uno screenshot iPhone + ritagliare la foto prodotto + creare pacchetto completo**:
  ```bash
  python3 -m sistema_tiktok_shop.cli analizza-screenshot "/percorso/screenshot.jpg"
  ```
- **Generare pacchetto da dati prodotto (o dallo scanner giornaliero)**:
  ```bash
  python3 -m sistema_tiktok_shop.cli genera-pacchetto --nome "..." --prezzo 19.90 --commissione-eur 3.20 --categoria "Skincare"
  ```
- **Eseguire scansione tendenze Italia + generare i pacchetti del giorno**:
  ```bash
  python3 -m sistema_tiktok_shop.cli scansione-giornaliera
  ```
- **Avviare il Pannello Web Italiano rapido (`http://127.0.0.1:8080`)**:
  ```bash
  ./avvia_pannello_tiktok.sh
  ```

## 5. Procedura per Scansione Browser Giornaliera (Step 2 / Automazione)
Quando esegui una scansione giornaliera con il browser di Antigravity:
1. Apri **TikTok Creative Center** (regione **Italy**, sezione *Top Products* / *Top Ads* categoria *Beauty & Personal Care*, più *Trending Songs Italy*) ed eventualmente **EchoTik** (classifica free Italia).
2. Individua **2-3 prodotti** tra 10€ e 28€ con forte estetica femminile 18-34, forma semplice (1-3 pezzi) e non presenti in `memoria/storico_prodotti.json`.
3. Genera i pacchetti completi tramite `sistema_tiktok_shop` salvandoli in `pacchetti_giornalieri/YYYY-MM-DD_<slug>.md` (con invio automatico su Telegram se configurato in `.env`).
4. Ricorda sempre nella checklist finale: **musica nativa in trend su TikTok** (zero voce robotica), **Carrello Arancione collegato** e toggle **"Contenuto generato dall'AI" attivo**.
