"""External Knowledge Base & Playbook Rules Ingestor (RAG Locale).

Combines:
1. Curated high-converting Italian TikTok Shop & Organic App Promo Playbook Rules.
2. Public Reddit .json scraper (r/TikTokShop, r/TikTokAffiliate, r/tiktokmarketing)
   with rotating User-Agents and SHA-256 deduplication.
3. Local document ingestion (/knowledge_base/*.txt, *.md, *.pdf) -> ChromaDB + SQLite.
"""

import hashlib
import logging
import random
import time
from pathlib import Path
from typing import Any, Dict, List, Optional
import requests
from pydantic import BaseModel, Field

from backend.config import settings
from backend.core import schemas
from backend.core.database import upsert_learned_rule, get_top_learned_rules
from backend.core.gemini_client import gemini_client
from backend.core.vector_store import vector_store

logger = logging.getLogger(__name__)

USER_AGENTS = [
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 14_4) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.4 Safari/605.1.15",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
    "TikTokAffiliateResearchBot/1.0 (Educational Local RAG; Mac OS X)",
]

SEED_PLAYBOOK_RULES: List[Dict[str, Any]] = [
    {
        "id": "seed-carousel-hook-open-loop",
        "rule_category": schemas.RuleCategory.HOOK.value,
        "rule_statement": (
            "Slide 1 deve aprire un curiosity loop visivo con max 9 parole in pillola bianca ad alto contrasto "
            "(es. '3 errori che non ti fanno abbronzare' o 'La felpa pesante che cercavo da mesi') senza svelare subito il brand."
        ),
        "target_niche": "GENERAL",
        "format_applicability": schemas.FormatApplicability.PHOTO_CAROUSEL.value,
        "confidence_weight": 1.5,
    },
    {
        "id": "seed-gym-clothing-day-by-day",
        "rule_category": schemas.RuleCategory.COLORWAY_SHOWCASE.value,
        "rule_statement": (
            "Per abbigliamento palestra e felpe, il carosello da 6-7 slide in formato '1 outfit per ogni giorno' "
            "o selfie allo specchio con luce reale aumenta i salvataggi oltre il 3% rispetto alle foto da catalogo."
        ),
        "target_niche": "CLOTHING_GYM",
        "format_applicability": schemas.FormatApplicability.PHOTO_CAROUSEL.value,
        "confidence_weight": 1.8,
    },
    {
        "id": "seed-hoodie-winter-trigger",
        "rule_category": schemas.RuleCategory.OFFER_FRAMING.value,
        "rule_statement": (
            "Per felpe invernali e capi termici, risolvi nella Slide 3 l'obiezione su peso del tessuto (GSM) e vestibilità "
            "dopo il lavaggio; chiudi sull'ultima slide indicando il carrello arancione in basso a sinistra."
        ),
        "target_niche": "HOODIES",
        "format_applicability": schemas.FormatApplicability.BOTH.value,
        "confidence_weight": 1.6,
    },
    {
        "id": "seed-app-promo-organic-reveal",
        "rule_category": schemas.RuleCategory.APP_DEMO_FLOW.value,
        "rule_statement": (
            "Per promuovere un'app mobile (es. abbronzatura/UV), NON mostrare mai l'app nella prima slide o nei primi 2 secondi: "
            "parti da un problema estetico reale (scottature, abbronzatura a metà), dai 2 consigli veri e rivela la schermata "
            "dell'app solo alla Slide 4-5 o a metà video come 'il trucco che uso io'."
        ),
        "target_niche": "MOBILE_APP_TANNING",
        "format_applicability": schemas.FormatApplicability.BOTH.value,
        "confidence_weight": 1.9,
    },
    {
        "id": "seed-app-promo-comment-bait",
        "rule_category": schemas.RuleCategory.CTA_TEXT.value,
        "rule_statement": (
            "Nelle campagne App Store organiche, chiudi mostrando chiaramente nome e icona dell'app sullo schermo iPhone "
            "('Si chiama GlowRay sull'App Store') invece di dire 'link in bio', evitando penalizzazioni di reach su TikTok."
        ),
        "target_niche": "MOBILE_APP_TANNING",
        "format_applicability": schemas.FormatApplicability.BOTH.value,
        "confidence_weight": 1.7,
    },
    {
        "id": "seed-video-pacing-3sec",
        "rule_category": schemas.RuleCategory.SLIDE_PACING.value,
        "rule_statement": (
            "Nei video brevi UGC italiani (10-16 secondi), cambia inquadratura ogni 2.8-3.5 secondi con zoom dinamico leggero "
            "e sottotitoli centrali nella safe zone (tra 250px e 1480px verticali) per massimizzare il completion rate."
        ),
        "target_niche": "GENERAL",
        "format_applicability": schemas.FormatApplicability.SHORT_VIDEO.value,
        "confidence_weight": 1.5,
    },
]


class ExtractedRulesBatch(BaseModel):
    rules: List[str] = Field(default_factory=list, description="Regole operative sintetiche estratte dal testo")


class PlaybookIngestor:
    """Manages ingestion of marketing intelligence into ChromaDB and SQLite."""

    def __init__(self):
        settings.KNOWLEDGE_BASE_DIR.mkdir(parents=True, exist_ok=True)

    def ensure_seed_playbook(self) -> int:
        """Seed high-confidence Italian TikTok Shop & App Growth rules if missing."""
        seeded = 0
        for rule in SEED_PLAYBOOK_RULES:
            upsert_learned_rule({
                "id": rule["id"],
                "rule_category": rule["rule_category"],
                "rule_statement": rule["rule_statement"],
                "target_niche": rule["target_niche"],
                "format_applicability": rule["format_applicability"],
                "confidence_weight": rule["confidence_weight"],
                "success_count": 3,
                "failure_count": 0,
            })
            vector_store.add_playbook_rule(
                doc_id=rule["id"],
                rule_text=rule["rule_statement"],
                metadata={
                    "source": "curated_seed",
                    "niche": rule["target_niche"],
                    "category": rule["rule_category"],
                    "format": rule["format_applicability"],
                    "weight": rule["confidence_weight"],
                },
            )
            seeded += 1
        return seeded

    def ingest_local_documents(self, directory: Optional[Path] = None) -> int:
        """Parse TXT, MD, and PDF documents inside /knowledge_base and store chunks in RAG."""
        kb_dir = Path(directory or settings.KNOWLEDGE_BASE_DIR)
        if not kb_dir.exists():
            return 0

        ingested_chunks = 0
        for file_path in sorted(kb_dir.rglob("*")):
            if not file_path.is_file() or file_path.name.startswith("."):
                continue

            ext = file_path.suffix.lower()
            raw_text = ""
            if ext in [".txt", ".md"]:
                raw_text = file_path.read_text(encoding="utf-8", errors="ignore")
            elif ext == ".pdf":
                try:
                    from pypdf import PdfReader
                    reader = PdfReader(str(file_path))
                    raw_text = "\n".join(page.extract_text() or "" for page in reader.pages)
                except Exception as e:
                    logger.warning(f"Errore lettura PDF {file_path}: {e}")
                    continue
            else:
                continue

            raw_text = raw_text.strip()
            if len(raw_text) < 40:
                continue

            rules = self._extract_actionable_rules(raw_text, source_label=file_path.name)
            for idx, r_text in enumerate(rules):
                chunk_id = "kb-" + hashlib.sha256(f"{file_path.name}:{idx}:{r_text}".encode()).hexdigest()[:14]
                vector_store.add_playbook_rule(
                    doc_id=chunk_id,
                    rule_text=r_text,
                    metadata={
                        "source": "local_doc",
                        "filename": file_path.name,
                        "category": "PLAYBOOK",
                    },
                )
                ingested_chunks += 1

        return ingested_chunks

    def scrape_reddit_subreddits(
        self,
        subreddits: Optional[List[str]] = None,
        limit_per_sub: int = 10,
        polite_delay_sec: float = 1.0
    ) -> int:
        """Fetch top posts from public Reddit .json endpoints and extract playbook rules."""
        subs = subreddits or ["TikTokShop", "TikTokAffiliate", "tiktokmarketing"]
        total_saved = 0

        for sub in subs:
            url = f"https://www.reddit.com/r/{sub}/top.json?t=month&limit={limit_per_sub}"
            headers = {"User-Agent": random.choice(USER_AGENTS)}
            try:
                resp = requests.get(url, headers=headers, timeout=12)
                if resp.status_code != 200:
                    logger.warning(f"Reddit r/{sub} ha risposto con HTTP {resp.status_code}")
                    continue

                payload = resp.json()
                children = payload.get("data", {}).get("children", [])
                for item in children:
                    post = item.get("data", {})
                    score = int(post.get("ups", 0))
                    title = (post.get("title") or "").strip()
                    selftext = (post.get("selftext") or "").strip()
                    if len(title) + len(selftext) < 60 or score < 5:
                        continue

                    combined = f"{title}\n{selftext[:1500]}"
                    extracted = self._extract_actionable_rules(combined, source_label=f"r/{sub}")
                    for idx, rule_line in enumerate(extracted):
                        doc_id = "reddit-" + hashlib.sha256(f"{sub}:{post.get('id')}:{idx}".encode()).hexdigest()[:14]
                        vector_store.add_playbook_rule(
                            doc_id=doc_id,
                            rule_text=rule_line,
                            metadata={
                                "source": "reddit",
                                "subreddit": sub,
                                "upvotes": score,
                            },
                        )
                        total_saved += 1

                if polite_delay_sec > 0:
                    time.sleep(polite_delay_sec)
            except Exception as e:
                logger.warning(f"Impossibile scaricare r/{sub}: {e}")

        return total_saved

    def retrieve_context_for_campaign(
        self,
        query: str,
        niche: str = "GENERAL",
        top_k: int = 5
    ) -> List[str]:
        """Combine SQLite weighted learned_rules and ChromaDB semantic playbook chunks."""
        # Assicura che il seed playbook sia presente
        if vector_store.get_stats()["external_playbook_count"] == 0:
            self.ensure_seed_playbook()

        db_rules = get_top_learned_rules(niche=niche, limit=top_k)
        semantic_hits = vector_store.query_playbook(query_text=query, n_results=top_k)
        evo_hits = vector_store.query_evolution_memory(query_text=query, n_results=3)

        merged: List[str] = []
        for r in db_rules:
            stmt = r["rule_statement"]
            if stmt not in merged:
                merged.append(stmt)
        for h in semantic_hits + evo_hits:
            txt = h.get("text", "")
            if txt and txt not in merged:
                merged.append(txt)

        return merged[: top_k + 3]

    def _extract_actionable_rules(self, text: str, source_label: str = "") -> List[str]:
        """Extract concise tactical rules using Gemini if configured, else deterministic chunking."""
        if settings.GEMINI_API_KEY:
            try:
                prompt = (
                    f"Estrai da questo testo proveniente da '{source_label}' tra 1 e 4 regole pratiche "
                    "e azionabili per creare video o caroselli TikTok ad alta conversione (hook, ritmo, CTA, "
                    "psicologia acquisto). Scrivi ogni regola in italiano sintetico.\n\n"
                    f"TESTO:\n{text[:3000]}"
                )
                batch = gemini_client.generate_structured(
                    prompt=prompt,
                    response_schema=ExtractedRulesBatch,
                    temperature=0.2,
                )
                if batch.rules:
                    return [r.strip() for r in batch.rules if len(r.strip()) > 20]
            except Exception as e:
                logger.warning(f"Fallback estrazione deterministica regole ({e})")

        # Fallback deterministico pulito: suddivide per paragrafi/bullet significativi
        paragraphs = [p.strip(" -•*\t") for p in text.splitlines() if len(p.strip()) >= 35]
        if not paragraphs:
            return [text[:350]]
        return [p[:350] for p in paragraphs[:6]]


playbook_ingestor = PlaybookIngestor()
