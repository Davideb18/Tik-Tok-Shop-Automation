---
name: tiktok-shop-italia
description: >-
  Manuale operativo per TikTok Shop Italia (donne italiane 18-34 anni, Beauty/Accessori/Casa/Regali).
  Usala per valutare screenshot del Marketplace TikTok Shop, progettare hook ad alto swipe/ritenzione
  e generare prompt realistici anti-AI per Google Flow (Nano Banana 3 + Veo 10s) e consegna in Bozze TikTok (Zernio).
---

# Skill Operativa: TikTok Shop Italia (Studio v2.2 — Zero Dati Mock)

## 1. Dati Reali & Regola Lingua
- Profilo attivo (`03_comune/profilo_account_tiktok.json`): `1.154` follower, `76%` donne, `18-34` anni (`74%`), `50%` Italia.
- **Mai eliminare i vecchi video** (penalizza reach); pubblicare **100% in italiano** per portare pubblico Italia sopra l'`85%` (il Carrello Arancione TikTok Shop Italia è visibile/acquistabile solo in Italia).
- Avatar (`01_tiktok_shop/dati/libreria_avatar.json`): di base `Solo Mani & Casa Vera` (1 sola mano femminile giovane 20-28 anni, zero volti inventati).

## 2. Valutazione Prodotto & Scontrino Italia
- Fascia ideale: **12€ – 32€** su **oggetti fisici auto-esplicativi** (1–3 pezzi: beauty tools solidi, accessori cozy/scrivania/casa, idee regalo senza taglia).
- Evita creme/sieri viso liquidi senza campione fisico da filmare sulla pelle.
- Smaschera sempre i prezzi coupon benvenuto (`0,70€`) calcolando il margine reale sul prezzo normale.

## 3. Regole Prompt Anti-AI & Hook ad Alta Ritenzione
Vedi [regole_realismo_slct.md](./riferimenti/regole_realismo_slct.md) e [archetipi_caroselli_italia.md](./riferimenti/archetipi_caroselli_italia.md):
1. **Zero cliché AI**: vietati `fairy lights`, `open notebook`, `handwritten`, `potted succulent`, `steaming mug`, `shallow depth of field`, `creamy bokeh`, `golden hour`, mani maschili rigide.
2. **Ottica vera da telefono**: fuoco profondo `f/2.4` 26mm iPhone su tutta la stanza, luce naturale neutra, inquadratura casuale decentrata, singola mano femminile giovane, Slide 3 macro su tessuto/materiale.
3. **Hook anti-scroll (Slide 1)**: mai mostrare il prodotto e mai fare domande chiuse da televendita; usare **loop aperto** (`->`) per spingere swipe oltre `3/4` slide.
4. **Titolo vs Descrizione TikTok**: separare sempre `title` (`<= 85` caratteri, zero hashtag) da `description` (caption + hashtag) per invio pulito via Zernio nelle **Bozze / Notifiche di sistema** dell'app TikTok.

## 4. Comandi Locali
- Pannello Web: `./avvia_tiktok_shop.sh` (`http://127.0.0.1:8080`)
- Test chiave Gemini: `python3 01_tiktok_shop/comando.py verifica-gemini`
- Analisi screenshot: `python3 01_tiktok_shop/comando.py analizza-screenshot "/percorso/file.jpg"`
- Ricerca mercato Italia: `python3 01_tiktok_shop/comando.py cerca-mercato --quanti 4`
- Pulizia file temporanei/orfani: `python3 01_tiktok_shop/comando.py pulisci`
- Suite test automatici: `python3 01_tiktok_shop/comando.py test`
