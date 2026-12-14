# Guida Rapida — TikTok Shop Studio (v2.2)

Tutto il progetto è ordinato in **3 cartelle** e si usa da una sola **Dashboard chiara (Bianca e Azzurra)** divisa in **3 passi**.

---

## 1. Avvio / Riavvio del Pannello

Nel Terminale, dentro la cartella del progetto (se era già aperto premi prima `CTRL + C`):
```bash
./avvia_tiktok_shop.sh
```
Poi apri o aggiorna nel browser (`Cmd + Shift + R`): **`http://127.0.0.1:8080`**

---

## 2. Regola Lingua Profilo (Fondamentale per Guadagnare)

- **Profilo attuale (`@glowy.tan_app`, 1.154 follower) -> 100% ITALIANO**: non eliminare i vecchi video; il Carrello Arancione TikTok Shop Italia appare e paga commissioni **solo agli utenti in Italia**.
- **App Abbronzatura (`GlowRay`) -> Secondo profilo nuovo in INGLESE**: collegabile nel **2° slot gratuito** del tuo account Zernio quando vorrai spingerla.

---

## 3. I 3 Passi nella Dashboard

### Passo 1 — Scegli Prodotto
- **Incolla 1–6 screenshot insieme (`Cmd + V`)**: Gemini legge prezzo reale (smascherando i coupon da `0,70€`), commissione e recensioni, estrae **1 sola foto riferimento pulita** (senza salvare file `sorgente_*` inutili) e mette i tuoi prodotti reali verificati sempre sopra le idee web.
- **Oppure clicca "Cerca 4 Prodotti Vincenti in Italia Oggi"**: trova idee solide tra `12€` e `32€` da cercare sul Marketplace sull'iPhone.

### Passo 2 — Crea Foto e Video
- **Scegli Stile Hook / Angolo**: puoi ruotare tra `POV Problema`, `Scettica -> Ricreduta`, `Anti-Spreco / Sotto Budget` e `Idea Regalo Furbo` per fare più contenuti diversi sullo stesso oggetto senza duplicati.
- **Foto anti-AI & Video 10s su Google Flow**: prompt 100% positivi con fuoco profondo `f/2.4` iPhone, singola mano femminile POV (zero volti finti, zero lucine/quaderni/bokeh), e Slide 3 macro ideale anche come Start Frame per **Google Flow -> Frames to Video**.
- **Scritte stile vero TikTok + `.ZIP`**: testo bianco con bordo nero (`Plus Jakarta Sans` 800, Safe Zone `800px` libera dalle icone a destra e dal Carrello Arancione in basso), Filtro Sensore iPhone e download `.ZIP` 1-click.
- **Titolo e Descrizione modificabili**: in sezione **D** puoi ritoccare Titolo (`<= 85` caratteri, zero `#`) e Descrizione prima di mandarli alle Bozze.

### Passo 3 — Manda in Bozze TikTok (Zernio 0€/mese)
- **Invio diretto su iPhone**: premi **"Invia Carosello Foto nelle Bozze di TikTok"** o carica il video `.mp4` da Google Flow e premi **"Invia Video MP4 nelle Bozze di TikTok"**.
- **Dove trovarlo sull'iPhone**: app TikTok (`@glowy.tan_app`) -> **Posta in arrivo -> Notifiche di sistema** -> tocca notifica Zernio -> aggiungi suono dai **Preferiti** (2s) + **Carrello Arancione** (`Aggiungi link -> Prodotto`) -> pubblica.
- **Impara dai numeri**: dopo `24–48h` carica screenshot statistiche da *TikTok Studio* nel Passo 3.

---

## 4. Ordine delle Cartelle
- `01_tiktok_shop/` — Motore attivo (`1` sola foto riferimento per prodotto, pulizia automatica file temporanei all'avvio).
- `02_app_glowray_archivio/` — Archivio separato app `GlowRay`.
- `03_comune/` — Dati reali profilo TikTok e `STATO_AVANZAMENTO.md`.
