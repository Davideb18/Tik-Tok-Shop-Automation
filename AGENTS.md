# Regole Agente — TikTok Shop Automation

1. **Leggi prima `03_comune/STATO_AVANZAMENTO.md`** e `GUIDA_COMPLETA.md` per riprendere subito senza sprecare crediti.
2. **NON ri-analizzare `02_app_glowray_archivio/`** finché l'utente non chiede di lavorare sull'app GlowRay.
3. **ZERO dati mock**: mai inventare personaggi/avatar finti (come nomi inventati), mai inventare cataloghi prodotti, prezzi, commissioni o canzoni. Se l'avatar non è configurato in `01_tiktok_shop/dati/profilo_avatar.json`, usa scene mani/prodotto. Se Gemini fallisce, riporta l'errore reale.
4. **Struttura attiva**:
   - `01_tiktok_shop/` (motore Python puro stdlib in `motore/`, UI in `interfaccia.html`, entrypoint `comando.py`, dati reali in `dati/`, pacchetti in `pacchetti_pronti/`).
   - `03_comune/profilo_account_tiktok.json` (dati reali profilo: 1.154 follower, 76% donne, 18-34, 50% Italia, non eliminare vecchi video).
   - `avvia_tiktok_shop.sh` (avvia pannello locale su `http://127.0.0.1:8080`).
