---
name: tiktok-shop-italia
description: >-
  Manuale operativo per TikTok Shop Italia (donne italiane 18-34 anni, Beauty/Skincare/Regali).
  Usala per valutare screenshot del Marketplace TikTok Shop e generare prompt realistici per
  Nano Banana 3 (Caroselli) e Google Flow Veo (Video 10s con micro-movimenti), senza dati mock.
---

# Skill Operativa: TikTok Shop Italia (Zero Dati Mock)

## 1. Dati Reali & Divieto di Mock
- Leggi i dati reali del profilo da `03_comune/profilo_account_tiktok.json` (1.154 follower, 76% donne, 18-34 anni, 50% Italia, **non eliminare mai i vecchi video**).
- Leggi `01_tiktok_shop/dati/profilo_avatar.json`:
  - Se `configurato: true`, usa ESATTAMENTE l'avatar dell'utente.
  - Se `configurato: false`, **NON inventare un personaggio o un nome finto**: usa scene realistiche con mani e prodotto su piano/specchio.
- Non inventare mai prezzi, commissioni, nomi di canzoni o cataloghi finti.

## 2. Regole di Valutazione Prodotto
- Fascia d'impulso italiana: **10€ - 28€** (oppure **4€ - 9,99€** di brand noto solo come esca per sbloccare i 6 video del Pilot Program).
- Forma semplice **1-3 pezzi** per generazioni AI dirette; se **> 4 pezzi** (es. kit 54 pennelli), usa le **foto reali ritagliate** nelle slide prodotto e l'AI solo per atmosfera.
- Rispetta la finestra consegna reale (`1-16 dic` Natale se arriva prima del 24/12; `17-31 dic` Capodanno/auto-regalo; `gen-feb` inverno).

## 3. Regole Prompt Realistici (Nano Banana 3 & Google Flow)
Vedi [regole_realismo_slct.md](./riferimenti/regole_realismo_slct.md) e [archetipi_caroselli_italia.md](./riferimenti/archetipi_caroselli_italia.md):
1. Ordine **SLCT** in inglese (`Subject -> Lighting -> Camera -> Technical`).
2. **Solo formulazione positiva** (zero negazioni tipo `no text`, `no blurry`, `no extra fingers`).
3. **Video Veo 10s**: solo 1 micro-movimento semplice da fotogramma verificato Nano Banana 3 (mai pennelli sugli occhi o azioni complesse delle dita).
4. **Testi TikTok Italia**: 100% italiano naturale, zero prezzi esatti al centesimo, zero `link in bio`, musica scelta nativamente in app TikTok, Carrello Arancione collegato e toggle **"Contenuto generato dall'AI"** attivo.

## 4. Comandi Locali
- Pannello Web: `./avvia_tiktok_shop.sh` (`http://127.0.0.1:8080`)
- Test chiave Gemini: `python3 01_tiktok_shop/comando.py verifica-gemini`
- Analisi screenshot: `python3 01_tiktok_shop/comando.py analizza-screenshot "/percorso/file.jpg"`
- Ricerca trend live (Google Search): `python3 01_tiktok_shop/comando.py cerca-trend --quanti 3`
