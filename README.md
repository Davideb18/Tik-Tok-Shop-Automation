# TikTok Shop Affiliate Automation Engine (Italy) 🇮🇹🚀

Piattaforma locale auto-evolutiva a costo zero per fare **TikTok Shop Affiliate Marketing in Italia** tramite agenti AI autonomi, analisi multimodale e modelli dinamici di Google AI Studio.

---

## ⚡ Caratteristiche Principali

- **100% Locale e Gratuito**: Nessun abbonamento SaaS esterno (niente Kalodata, FastMoss o API a pagamento).
- **Zero Modelli Hardcoded**: Configurazione dinamica in `.env` per puntare liberamente ai modelli più recenti di Google AI Studio (`gemini-3.5-flash-lite`, `gemini-3.8-flash`, `gemini-3.8-pro`, `imagen-3.0-generate-002`, `text-embedding-004`).
- **One-Click Product Hunter & Avvocato del Diavolo**:
  - Valutazione cinica matematica del margine netto e delle views necessarie per raggiungere 50€-200€/mese.
  - Matrice di Rischio Morfologico IA (1-10) per prevenire allucinazioni e ban per *Product Mismatch*.
- **Reverse Engineering Multimodale**: Analisi automatica dei caroselli e video competitor su TikTok per estrarre hook, ritmo e obiezioni.
- **Regista Autonomo UGC**: Generazione di contenuti con estetica amatoriale iPhone credibile per il pubblico italiano.
- **Post-Produzione & Anti-Ban**: Rendering Pillow 1080x1920 rispettando le safe area TikTok, audio `edge-tts` italiano e verifica policy anti-ban.
- **Memoria Continua & Loop Post-Mortem**: SQLite WAL + ChromaDB vettoriale per aggiornare dinamicamente i pesi delle regole in base alle performance reali a 24h, 72h e 7 giorni.

---

## 🏗️ Architettura a 7 Moduli Agentici

```
Tik Tok Shop Automation/
├── backend/
│   ├── config.py                 # Pydantic Settings & dynamic model resolution
│   ├── main.py                   # FastAPI REST API entrypoint
│   ├── core/
│   │   ├── database.py           # SQLite WAL connection & 6 relational tables
│   │   ├── vector_store.py       # ChromaDB local persistent vector store
│   │   ├── gemini_client.py      # Google GenAI unified SDK wrapper
│   │   └── schemas.py            # Typed Pydantic data contracts
│   └── modules/
│       ├── m1_knowledge_base/    # Reddit JSON scraper & local PDF/TXT RAG
│       ├── m2_product_hunter/    # Direct link parser, screenshot OCR, Playwright auto-hunter
│       ├── m3_reverse_engineer/  # Competitor video & carousel dual downloader
│       ├── m4_director/          # UGC prompt engine, rembg compositing, vision QA gate
│       ├── m5_post_production/   # Pillow 1080x1920 slides, edge-tts, MoviePy/FFmpeg
│       ├── m6_delivery/          # Telegram Bot & export packages
│       └── m7_continuous_memory/ # Public scraper 24h/72h/7d & rule evolver
├── frontend/                     # React + Vite + Tailwind dashboard
├── storage/                      # Directory isolate per download e generazioni
└── knowledge_base/               # Guide, PDF e trascrizioni dell'utente
```

---

## 🛠️ Installazione & Setup

### 1. Prerequisiti
- Python 3.9+
- Chrome / Chromium (gestito da Playwright)

### 2. Creazione Virtual Environment
```bash
python3 -m venv .venv
source .venv/bin/activate
```

### 3. Installazione Dipendenze
```bash
pip install -r backend/requirements.txt
playwright install chromium
```

### 4. Configurazione `.env`
Copia il file di esempio e inserisci la tua chiave API gratuita di Google AI Studio:
```bash
cp .env.example .env
```
Modifica `.env`:
```env
GEMINI_API_KEY=tua_chiave_google_ai_studio
MODEL_TEXT_FAST=gemini-3.5-flash-lite
MODEL_MULTIMODAL=gemini-3.8-flash
MODEL_REASONING_PRO=gemini-3.8-pro
MODEL_IMAGE_GEN=imagen-3.0-generate-002
MODEL_EMBEDDING=text-embedding-004

MONTHLY_INCOME_GOAL_EUR=100.0
```

---

## 🚀 Avvio del Backend

```bash
source .venv/bin/activate
uvicorn backend.main:app --host 127.0.0.1 --port 8000 --reload
```

- **Health Check & Diagnostica**: `http://127.0.0.1:8000/health`
- **Swagger / OpenAPI Docs**: `http://127.0.0.1:8000/docs`

---

## 🧪 Esecuzione Test Automatizzati

```bash
source .venv/bin/activate
PYTHONPATH=. pytest backend/tests/ -v
```

---

## 📄 Licenza

Distribuito sotto licenza MIT.

