# Guida Rapida — TikTok Shop Studio (3 Passi)

Tutto il progetto è ordinato in **3 cartelle** e si usa da una sola **Dashboard chiara (Bianca e Azzurra)** divisa in **3 passi**.

---

## 1. Avvio / Riavvio del Pannello

Nel Terminale, dentro la cartella del progetto (se era già aperto premi prima `CTRL + C`):
```bash
./avvia_tiktok_shop.sh
```
Poi apri o aggiorna nel browser: **`http://127.0.0.1:8080`**

---

## 2. Regola Lingua Profilo (Fondamentale per Guadagnare)

- **Profilo attuale da 1.154 follower -> 100% ITALIANO**: il Carrello Arancione di TikTok Shop Italia appare e paga commissioni **solo agli utenti in Italia**. Scrivere scritte e caption in italiano sposta l'algoritmo dal tuo 50% Italia attuale verso l'85-90% Italia.
- **App Abbronzatura (`GlowRay`) -> Apri un secondo profilo nuovo in INGLESE**: per spingere i download di un'app sull'App Store non servono 1.000 follower, mentre TikTok Shop richiede obbligatoriamente i 1.000+ follower che hai già su questo account.

---

## 3. Come Funzionano i 3 Passi nella Dashboard

### Passo 1 — Scegli Prodotto (*Quale ti fa guadagnare di più?*)
- **Incolla più screenshot insieme (`Cmd + V`)**: fai 2-4 screenshot della scheda TikTok Shop (foto pulita, prezzo/commissione, recensioni/video) e premi **"Analizza e Metti in Classifica"**.
- **Oppure cerca prodotti vincenti oggi**: clicca **"Cerca 4 Prodotti Vincenti in Italia Oggi"** (usa feed live italiani senza consumare quote extra Gemini).
- **Classifica 0–100**: premia oggetti fisici auto-esplicativi tra `12€` e `32€` e smaschera i finti prezzi da `0,70€` dei coupon benvenuto.

### Passo 2 — Crea Foto e Video (*Realismo Telefono + Scritte Vere TikTok + `.ZIP`*)
- **Foto realistiche senza effetto AI**: le istruzioni eliminano lucine, piantine, tazze fumanti, quaderni con scritte finte, mani maschili rigide e sfocature da reflex, forzando **tutto a fuoco (`f/2.4` iPhone)**, luce neutra di stanza italiana e una sola mano femminile naturale (con Slide 3 macro sul materiale).
- **Scritte stile vero TikTok + Filtro Sensore iPhone**: carica le 4 foto generate nei riquadri -> la Dashboard applica il testo bianco con **contorno nero netto** (`Plus Jakarta Sans` 800, zero targhette bianche schiacciate), posizione regolabile (`In Alto` / `Al Centro` / `Sopra il Carrello`) e un **Filtro Sensore iPhone Vero** (attenua i colori artificiali e aggiunge micro-grana reale).
- **Download `.ZIP` in 1 click**: premi **"Scarica Tutte le Slide Pronte (.ZIP)"** per scaricare subito un singolo archivio `.zip` con tutte le slide `1080×1920` + descrizione (mai bloccato da Safari o Chrome), oppure `⬇` sotto ogni singola slide.
- **Volto opzionale**: se per un prodotto moda/capelli vuoi creare un volto ricorrente, apri la tendina *"Opzionale: vuoi creare e salvare un volto ricorrente?"* in cima al Passo 2.

### Passo 3 — Manda in Bozze TikTok & Statistiche
- **Invio diretto nelle Bozze dell'app TikTok**:
  1. **Foto Carosello + Video MP4 (Consigliato — Postiz)**: collega una sola volta il tuo account TikTok su Postiz e incolla la `POSTIZ_API_KEY` in fondo al Passo 3. Quando premi **"Invia Ora Direttamente nelle Bozze di TikTok"**, le slide `1080×1920` (o il video MP4 caricato) arrivano come notifica pronta nelle **Bozze / Inbox** della tua app TikTok sull'iPhone: apri la bozza, tocchi *"Aggiungi link -> Prodotto"* (Carrello Arancione), scegli una musica italiana in trend e pubblichi.
  2. **Solo Video MP4 gratis (Token TikTok Developer)**: in alternativa puoi incollare un `TIKTOK_ACCESS_TOKEN` con permesso `video.upload` per mandare i file `.mp4` dritti nell'Inbox dell'app TikTok.
  3. **Alternativa rapida gratis (Telegram)**: invia slide `1080×1920` + descrizione già pronte sul telefono.

---

## 4. Ordine delle Cartelle
- `01_tiktok_shop/` — Studio v2.1 attivo.
- `02_app_glowray_archivio/` — Archivio separato dell'app `GlowRay`.
- `03_comune/` — Statistiche reali profilo TikTok e `STATO_AVANZAMENTO.md`.
