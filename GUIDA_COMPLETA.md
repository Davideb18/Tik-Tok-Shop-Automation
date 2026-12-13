# Guida Semplice — TikTok Shop Studio

Tutto il progetto è ordinato in **3 cartelle** e si usa da una sola **Dashboard chiara (Bianca e Azzurra)** divisa in **4 passi numerati**.

---

## 1. Avvio in 2 Secondi

Apri il Terminale nella cartella del progetto e scrivi:
```bash
./avvia_tiktok_shop.sh
```
Poi apri nel browser: **`http://127.0.0.1:8080`**

---

## 2. Come Funzionano i 4 Passi nella Dashboard

### Passo 1 — Scegli Prodotto (*Quale ti fa guadagnare di più?*)
- **Carica l'intera scheda prodotto (più foto insieme)**: da *Duplicazione iPhone* fai 2, 3 o 4 screenshot dello stesso prodotto (le foto pulite scorrendo a destra, il prezzo/commissione, le recensioni e i video sotto) e premi **`Cmd + V`** più volte nella Dashboard, poi clicca **"Analizza e Metti in Classifica"**.
- **Oppure cerca prodotti vincenti in automatico**: clicca **"Cerca 4 Prodotti Vincenti in Italia Oggi"** (cerca solo oggetti pratici e idee regalo tra 12€ e 32€ che si vendono facilmente senza dover spalmare creme sul viso) oppure **"Importa Elenco Prodotti da Screenshot Classifica"**.
- **La Classifica**: ordina da sola tutti i prodotti da **0 a 100**, smaschera i finti prezzi da 0,70€ (coupon primo ordine) calcolando il prezzo vero, e mette in cima il prodotto #1 su cui lavorare.

### Passo 2 — Crea Foto e Video (*Foto rifatte pulite + Slide 1080×1920*)
- **Niente foto brutte del venditore**: il sistema isola una singola variante reale del tuo oggetto (buttando via bollini e collage cinesi) e prepara **4 foto rifatte pulite** in stile vero iPhone in una casa italiana, più **1 Idea Video Particolare** e il **Video da 10 secondi**.
- **Impaginazione automatica 1080×1920**: carica nei 4 riquadri le foto scaricate da Google Flow -> la Dashboard le ritaglia già in formato verticale TikTok e **stampa sopra le scritte in italiano** nella zona sicura (lontano dal Carrello Arancione in basso). Premi **"Scarica Tutte le Slide Pronte"**.

### Passo 3 — Persone e Stili (*Libreria Avatar*)
- Di base usa **"Solo Mani & Casa Vera"** (che sugli oggetti da casa/scrivania/accessori sembra 100% reale e vende più dei volti finti).
- Quando vuoi creare un volto ricorrente, clicca **"1. Prepara Istruzioni per il Nuovo Volto"**: il sistema studia l'acquirente italiano di quel prodotto, ti dà le istruzioni per generarlo su Google Flow e lo salva nella tua libreria riutilizzabile.

### Passo 4 — Invia all'iPhone & Risultati
- **Invio diretto su Telegram (0€, zero AirDrop)**: se crei in 1 minuto un bot gratuito su Telegram (`@BotFather`) e incolli Token e Chat ID in fondo al Passo 4, con 1 click ti mandi tutte le slide `1080×1920` già titolate e la descrizione pronta direttamente sull'iPhone.
- **Impara da cosa vende davvero**: fai uno screenshot delle statistiche di un post da *TikTok Studio* e caricalo nel Passo 4: il sistema legge visualizzazioni, click sul carrello e ordini, salvando la lezione per migliorare i contenuti successivi.
- **Pronto per le API future**: quando vorrai collegare `fal.ai` (Kling Video) e `Postiz` (invio diretto nelle Bozze di TikTok), ti basterà incollare le chiavi in fondo al Passo 4 senza cambiare nulla del metodo di lavoro.

---

## 3. Ordine delle Cartelle
- `01_tiktok_shop/` — Tutto il nuovo Studio attivo adesso.
- `02_app_glowray_archivio/` — Il vecchio progetto dell'app abbronzatura tenuto da parte per il futuro.
- `03_comune/` — Dati del tuo account TikTok e `STATO_AVANZAMENTO.md`.
