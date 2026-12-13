# Regole di Realismo SLCT per Nano Banana 3 & Google Flow Veo

Adattato da `Creatify-AI/ai-ad-prompt-guide` e ottimizzato per **Nano Banana 3** (immagini/caroselli) e **Google Flow Veo / Omni 1.2** (video UGC 9:16).

## 1. Struttura Obbligatoria SLCT
Ogni prompt visivo deve seguire esattamente questi 4 blocchi:
- **Subject**: chi o cosa è nell'inquadratura, posizione spaziale precisa, abbigliamento/avatar bloccato e riferimento esatto al prodotto allegato (`the exact product from the attached reference image, preserving identical shape, color, cap, and label layout`).
- **Lighting**: fonte luminosa fisica reale (`soft natural December afternoon window light entering from the left, mixed with warm out-of-focus fairy lights in the background`). Mai luci da studio patinate.
- **Camera**: comportamento reale di uno smartphone tenuto a mano (`vertical 9:16 eye-level candid framing, natural handheld micro-sway, close-up from chest up`).
- **Technical**: ottica reale (`shot on iPhone 16 Pro 24mm main lens, f/1.78 natural shallow depth of field, authentic skin texture, subtle smartphone sensor grain, clean unobstructed frame`).

## 2. Le 5 Regole Anti-Allucinazione
1. **Esplicitazione Spaziale**: specifica sempre dove si trova il prodotto rispetto alla mano o al piano (`resting upright in the center of a beige linen bedspread`, `cradled naturally in her right palm at collarbone height`).
2. **Limite Entità**: massimo **1 persona + 1 prodotto singolo (1-3 pezzi)** nell'inquadratura. Se il prodotto è un kit multi-pezzo (> 5 pezzi), non generarlo con AI: usa la foto reale ritagliata del venditore.
3. **Zero Negazioni (Positive Framing)**: non inserire mai parole come `no extra fingers`, `no text`, `no distortion`, `no watermark`, `not blurry`. Sostituiscile con: `anatomically natural five-finger grip`, `clean unobstructed image`, `sharp original label detail`.
4. **Ancoraggi Ottici Reali**: evita parole finte come `hyperrealistic, 8k masterpiece, cinematic CGI`. Usa riferimenti da fotocamera telefono reale (`raw candid iPhone 16 Pro capture, slight natural motion softness, lived-in Italian bedroom`).
5. **Regola Micro-Movimento per Video Veo**:
   - **CONSENTITO**: leggera rotazione di 10-15 gradi del flacone/palette verso la luce della finestra; ragazza che tiene il prodotto vicino al viso, sbatte le palpebre naturalmente e accenna un sorriso; lento movimento handheld di avvicinamento sul prodotto appoggiato su un vassoio natalizio.
   - **VIETATO**: aprire tappi a vite, spalmare creme sul viso, usare pennelli trucco sugli occhi, aprire cerniere, cambiare 3 azioni complesse nella stessa clip.

## 3. Strategia Video 8-12 Secondi Senza Artefatti
- **Passo A**: genera prima il fotogramma iniziale 9:16 con **Nano Banana 3** allegando `[Foto Prodotto Ritagliata]` (più la foto avatar reale dell'utente solo se configurata in `01_tiktok_shop/dati/profilo_avatar.json`).
- **Passo B**: verifica in 3 secondi che mani e confezione siano fedeli.
- **Passo C**: passa quel fotogramma a **Google Flow Veo** (*Frames to Video*) chiedendo **8-10 secondi** con **un solo micro-movimento continuo** (oppure 2 clip semplici da 4-5s unite in sequenza direttamente nell'app TikTok insieme a 1 foto reale ravvicinata del prodotto).
