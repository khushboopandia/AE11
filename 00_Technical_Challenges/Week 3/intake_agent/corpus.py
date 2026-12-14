"""Corpus retrieval (adapted from Week 2 index.py and tools.py).

search_corpus(phrase, age_years) returns the corpus sections that match a caregiver phrase, for the child's age band.
The vector store is built once per process. Qdrant is on disk, so embedding happens only the first time.
Delete qdrant_storage/ if the corpus, chunking or embedding model changes.
"""
import re
from functools import lru_cache
from pathlib import Path
from typing import Optional
import atexit

from pydantic import BaseModel

ROOT = Path(__file__).resolve().parent.parent
CORPUS_PATH = ROOT / "data" / "symptom_category_corpus_v0_1.txt"
QDRANT_PATH = ROOT / "qdrant_storage"
COLLECTION = "concern_domain_knowledge_base"
EMBEDDING_MODEL = "text-embedding-3-small"
TOP_K = 5
SCORE_CUTOFF = 0.4
AGE_BANDS = ["Age band: all ages", "Age band: under 4 years", "Age band: 4 to 5 years",
             "Age band: 6 to 11 years", "Age band: 12 to 17 years"]


class Chunk(BaseModel):
    chunk_id: int
    category: str
    age_band: str
    text: str
    score: float = 0.0


def allowed_age_bands(age_years: float) -> list[str]:
    """Age 7.2 -> ['Age band: all ages', 'Age band: 6 to 11 years']"""
    if age_years < 4:
        band = "under 4 years"
    elif age_years < 6:
        band = "4 to 5 years"
    elif age_years < 12:
        band = "6 to 11 years"
    elif age_years < 18:
        band = "12 to 17 years"
    else:
        band = None
    return ["Age band: all ages"] + ([f"Age band: {band}"] if band else [])


def probe_text(chunk_text: str) -> str:
    """The 'Useful to find out: ...' line of a chunk, or '' if it has none."""
    for line in chunk_text.splitlines():
        if line.strip().lower().startswith("useful to find out:"):
            return line.split(":", 1)[1].strip()
    return ""


def load_section_chunks(corpus_path: Path = CORPUS_PATH) -> list[Chunk]:
    """One chunk per corpus section. chunk_id is the section's position, as in Week 2."""
    text = Path(corpus_path).read_text(encoding="utf-8")
    chunks = []
    for block in re.split(r"\n\s*\n", text.strip()):
        block = block.strip()
        if not block.startswith("Category: "):
            continue
        block = re.split(r"\n#{5,}", block)[0].strip()
        header = block.split("\n")[0]
        category = header.split("|")[0].replace("Category:", "").strip()
        band = next((b for b in AGE_BANDS if b in header), None)
        if band is None:
            raise ValueError(f"No known age band in header: {header!r}")
        chunks.append(Chunk(chunk_id=len(chunks), category=category, age_band=band, text=block))
    return chunks


@lru_cache(maxsize=1)
def _vectorstore():
    # Imported here so the rest of the package works without Qdrant installed.
    from langchain_core.documents import Document
    from langchain_openai import OpenAIEmbeddings
    from langchain_qdrant import QdrantVectorStore
    from qdrant_client import QdrantClient
    from qdrant_client.http.models import Distance, VectorParams

    embeddings = OpenAIEmbeddings(model=EMBEDDING_MODEL)
    client = QdrantClient(path=str(QDRANT_PATH))
    atexit.register(client.close)
    if not client.collection_exists(COLLECTION):
        dim = len(embeddings.embed_query("test"))
        client.create_collection(COLLECTION, vectors_config=VectorParams(size=dim, distance=Distance.COSINE))
    store = QdrantVectorStore(client=client, collection_name=COLLECTION, embedding=embeddings)
    if client.count(COLLECTION).count == 0:
        docs = [Document(page_content=c.text, metadata={"chunk_id": c.chunk_id, "category": c.category, "age_band": c.age_band})
                for c in load_section_chunks()]
        store.add_documents(docs)
    return store


def search_corpus(phrase: str, age_years: Optional[float]) -> list[Chunk]:
    """Chunks for this phrase in the child's age band (plus 'all ages'), best first, above the score cutoff."""
    from qdrant_client import models

    allowed = allowed_age_bands(age_years if age_years is not None else 8.0)
    flt = models.Filter(must=[models.FieldCondition(key="metadata.age_band", match=models.MatchAny(any=allowed))])
    age = f"{age_years:g} years" if age_years is not None else "unknown age"
    results = _vectorstore().similarity_search_with_score(f"ChildAge: {age} {phrase}", k=TOP_K, filter=flt)
    return [
        Chunk(chunk_id=d.metadata["chunk_id"], category=d.metadata["category"], age_band=d.metadata["age_band"],
              text=d.page_content, score=score)
        for d, score in results if score >= SCORE_CUTOFF
    ]