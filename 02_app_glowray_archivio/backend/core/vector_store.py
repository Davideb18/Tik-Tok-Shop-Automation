"""Local Persistent Vector Store using ChromaDB.

Manages external strategy playbook chunks (Reddit, PDF guides) and
internal campaign evolution memory for continuous self-improvement.
"""

from pathlib import Path
from typing import Any, Dict, List, Optional
import chromadb
from chromadb.config import Settings as ChromaSettings

from backend.config import settings


class LocalVectorStore:
    """Thread-safe persistent vector database wrapper."""

    def __init__(self, persist_directory: Optional[Path] = None):
        self.persist_directory = str(persist_directory or settings.CHROMA_PATH)
        Path(self.persist_directory).mkdir(parents=True, exist_ok=True)
        
        self.client = chromadb.PersistentClient(
            path=self.persist_directory,
            settings=ChromaSettings(anonymized_telemetry=False)
        )
        
        # 1. External Playbook: Estratto da Reddit, Guide PDF, Trascrizioni YT
        self.playbook_collection = self.client.get_or_create_collection(
            name="external_playbook",
            metadata={"description": "Regole pratiche e pattern estratti da competitor e community"}
        )
        
        # 2. Internal Evolution: Post-Mortem e memorie delle campagne reali
        self.evolution_collection = self.client.get_or_create_collection(
            name="internal_evolution",
            metadata={"description": "Memoria evolutiva causale delle campagne pubblicate"}
        )

    # -----------------------------------------------------------------------
    # External Playbook Operations
    # -----------------------------------------------------------------------

    def add_playbook_rule(
        self,
        doc_id: str,
        rule_text: str,
        metadata: Dict[str, Any]
    ) -> None:
        """Add or update an external playbook rule chunk."""
        # Sanitize metadata (ChromaDB requires primitives: str, int, float, bool)
        clean_meta = {
            k: v if isinstance(v, (str, int, float, bool)) else str(v)
            for k, v in metadata.items()
        }
        self.playbook_collection.upsert(
            ids=[doc_id],
            documents=[rule_text],
            metadatas=[clean_meta]
        )

    def query_playbook(
        self,
        query_text: str,
        n_results: int = 5,
        where_filter: Optional[Dict[str, Any]] = None
    ) -> List[Dict[str, Any]]:
        """Query external playbook for actionable tactics matching the query."""
        results = self.playbook_collection.query(
            query_texts=[query_text],
            n_results=n_results,
            where=where_filter
        )
        output = []
        if results and results["documents"]:
            docs = results["documents"][0]
            metas = results["metadatas"][0] if results["metadatas"] else [{}] * len(docs)
            distances = results["distances"][0] if "distances" in results and results["distances"] else [0.0] * len(docs)
            ids = results["ids"][0] if results["ids"] else [""] * len(docs)
            for doc_id, doc, meta, dist in zip(ids, docs, metas, distances):
                output.append({
                    "id": doc_id,
                    "text": doc,
                    "metadata": meta,
                    "distance": dist
                })
        return output

    # -----------------------------------------------------------------------
    # Internal Evolution Operations
    # -----------------------------------------------------------------------

    def add_evolution_insight(
        self,
        insight_id: str,
        insight_text: str,
        metadata: Dict[str, Any]
    ) -> None:
        """Add post-mortem campaign insight into evolutionary memory."""
        clean_meta = {
            k: v if isinstance(v, (str, int, float, bool)) else str(v)
            for k, v in metadata.items()
        }
        self.evolution_collection.upsert(
            ids=[insight_id],
            documents=[insight_text],
            metadatas=[clean_meta]
        )

    def query_evolution_memory(
        self,
        query_text: str,
        n_results: int = 5,
        where_filter: Optional[Dict[str, Any]] = None
    ) -> List[Dict[str, Any]]:
        """Query internal memory for past performance patterns and lessons learned."""
        results = self.evolution_collection.query(
            query_texts=[query_text],
            n_results=n_results,
            where=where_filter
        )
        output = []
        if results and results["documents"]:
            docs = results["documents"][0]
            metas = results["metadatas"][0] if results["metadatas"] else [{}] * len(docs)
            distances = results["distances"][0] if "distances" in results and results["distances"] else [0.0] * len(docs)
            ids = results["ids"][0] if results["ids"] else [""] * len(docs)
            for doc_id, doc, meta, dist in zip(ids, docs, metas, distances):
                output.append({
                    "id": doc_id,
                    "text": doc,
                    "metadata": meta,
                    "distance": dist
                })
        return output

    def get_stats(self) -> Dict[str, int]:
        """Return total document counts across collections."""
        return {
            "external_playbook_count": self.playbook_collection.count(),
            "internal_evolution_count": self.evolution_collection.count()
        }


vector_store = LocalVectorStore()

