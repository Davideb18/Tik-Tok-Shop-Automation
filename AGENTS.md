# Regole Rapide Agente — TikTok Shop Italia Automation

1. **Risparmio Crediti Obbligatorio**: Prima di esplorare il repository, leggi sempre `STATO_AVANZAMENTO.md`. NON ri-analizzare le cartelle legacy `backend/` e `frontend/` (sono archiviate per uso futuro sull'app `GlowRay` e richiedevano `.venv`/`node_modules` rimossi).
2. **Architettura Attiva**: Tutto il sistema operativo per TikTok Shop Italia vive in:
   - `sistema_tiktok_shop/` (motore Python 3.9+ puro standard library, zero dipendenze esterne, zero latenza di avvio, ritaglio foto nativo via macOS `sips`).
   - `.agents/skills/tiktok-shop-italia/SKILL.md` (skill operativa per scanner giornaliero, valutazione estetica/margini e generazione prompt SLCT per Nano Banana 3 e Google Flow Veo).
   - `memoria/` (`avatar_ufficiale.json` e `storico_prodotti.json` anti-duplicati).
   - `pacchetti_giornalieri/` (output pronti copia-incolla `.md` + foto prodotto ritagliate).
   - `avvia_pannello_tiktok.sh` (avvia il pannello web italiano su `http://127.0.0.1:8080`).
3. **Target Profilo Bloccato**: Account TikTok esistente da 1.154+ follower (non eliminare vecchi video), audience **76% donne, 74% fascia 18-34 anni (nuovi follower 25-34), focus 100% lingua italiana** per massimizzare visibilità Carrello Arancione in Italia.
