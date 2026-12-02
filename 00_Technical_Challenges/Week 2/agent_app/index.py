"""Stage 1: load, split, embed the corpus, and hand back a retriever.

YOUR CODE GOES HERE. `build_retriever` raises NotImplementedError.

You did all of this in the Session 4 notebook (`Agentic_RAG_From_Scratch.ipynb`,
Task 4). Two differences here:
  - `api.py` calls this exactly once, in the FastAPI lifespan, and holds the retriever for
    the life of the process — never once per request (Week 1's CLI re-embedded every run).
  - Qdrant is **on disk**, not `:memory:`. It memory-maps its files, so the collection
    survives restarts — you embed once, ever, and later boots load from disk for free.
"""

from pathlib import Path

from langchain_core.retrievers import BaseRetriever
from langchain_openai import OpenAIEmbeddings
from langchain_qdrant import QdrantVectorStore
from qdrant_client import QdrantClient
from qdrant_client.http.models import Distance, VectorParams
from langchain_core.documents import Document

import re
from collections import Counter

DATA_DIR = Path(__file__).resolve().parent.parent / "data"
QDRANT_PATH = Path(__file__).resolve().parent.parent / "qdrant_storage"  # on-disk, gitignored
AGE_BANDS=["Age band: all ages", "Age band: under 4 years", "Age band: 4 to 5 years", "Age band: 6 to 11 years", "Age band: 12 to 17 years"]

# gpt-5.4-mini: newest-gen, strong tool-calling, fast + cheap for repeated runs.
# (gpt-5.6-luna/terra are reasoning-only and can't tool-call over chat completions.)
CHAT_MODEL = "gpt-5.4-mini"
EMBEDDING_MODEL = "text-embedding-3-small"

def load_section_chunks(corpus_path: Path) -> list[Document]:
    """One Document per corpus section, each starting with its 'Category: ...' header line.

    Metadata on every chunk:
      chunk_id : position in the list (int, matches Source.chunk_id)
      category : the domain id from the header, e.g. 'sleep'
      age_band : the header's band label, with the 'Age band: ' prefix kept
    """
    text = Path(corpus_path).read_text(encoding="utf-8")
    if not text.strip():
        raise ValueError("Corpus text cannot be empty.")

    # 1. Split at blank lines; keep only blocks that start with a section header.
    #    This drops the preamble and any banner that sits alone after a blank line.
    sections = []
    for block in re.split(r"\n\s*\n", text.strip()):
        block = block.strip()
        if not block.startswith("Category: "):
            continue
        # 2. A banner glued to the end of a section (no blank line before it) starts with a
        #    row of '#'. Cut from there on.
        block = re.split(r"\n#{5,}", block)[0].strip()
        sections.append(block)

    # 3. Build one Document per section, with metadata taken from its header line.
    chunks = []
    for idx, section in enumerate(sections):
        header = section.split("\n")[0]

        category = header.split("|")[0].replace("Category:", "").strip()

        age_band = next((band for band in AGE_BANDS if band in header), None)
        if age_band is None:
            raise ValueError(f"No known age band in header: {header!r}")

        chunks.append(
            Document(
                page_content=section,
                metadata={"chunk_id": idx, "category": category, "age_band": age_band},
            )
        )

    # 4. Sanity check you can read at a glance: 15 categories x 5 sections = 75 for v0.1.
    by_category = Counter(c.metadata["category"] for c in chunks)
    print(f"{len(chunks)} section chunks across {len(by_category)} categories")
    return chunks

def build_retriever(corpus_path: Path, k: int = 3) -> BaseRetriever:
    """Load the corpus, split it, embed it into Qdrant, and return a retriever.

    Args:
        corpus_path: the .txt file to index.
        k: how many chunks the retriever returns per query.

    Returns:
        A LangChain retriever (`vector_store.as_retriever(...)`) ready to `.invoke(query)`.

    The moves, all from Session 4 Task 4 (now on disk):
      1. `TextLoader(corpus_path).load()` -> Documents.
      2. `RecursiveCharacterTextSplitter(chunk_size=500, chunk_overlap=100)` -> chunks.
      3. `OpenAIEmbeddings(model=EMBEDDING_MODEL)`, and an on-disk client:
             client = QdrantClient(path=str(QDRANT_PATH))
         Create the collection only if it's missing (`client.collection_exists(name)`), build a
         `QdrantVectorStore`, and `.add_documents(chunks)` ONLY when the collection is empty
         (`client.count(name).count == 0`) — otherwise reuse what's already on disk.
      4. `vector_store.as_retriever(search_kwargs={"k": k})`.

    Two things persistence forces you to get right:
      - Idempotency: don't re-create or re-embed an index that already exists, or you pay to
        embed every boot (and `create_collection` throws on a collision). Guard both.
      - `chunk_id`: the chunk's position in the split list is the only id you have. Stamp it
        into metadata (`chunk.metadata["chunk_id"] = i`) BEFORE adding — it's what makes
        `Source.chunk_id` mean anything, and once on disk you can't add it retroactively.

    Note: on-disk Qdrant locks its folder to one client, so one server owns it at a time.
    Delete `qdrant_storage/` if you change the corpus, chunking, or embedding model.
    Hosted/shared instead? Run a Qdrant server and swap the client for
    `QdrantClient(url="http://localhost:6333")` — that's the multi-process production path.
    """

    # Step 1. Load the documents.
    chunks = load_section_chunks(corpus_path)

    # Checks to make sure chunking worked as expected.
    print("first chunk metadata:", chunks[0].metadata)
    print("number of chunks:", len(chunks), "(expect 75)")

    by_category = Counter(c.metadata["category"] for c in chunks)
    print("categories:", len(by_category), "(expect 15)")
    print("sections per category:", sorted(set(by_category.values())), "(expect [5])")
    print("age bands:", dict(Counter(c.metadata["age_band"] for c in chunks)))

    leaks = [
        c.metadata["chunk_id"]  
        for c in chunks
        if "####" in c.page_content or "CATEGORY " in c.page_content
    ]
    print("chunks with banner text:", leaks or "none")

    longest = max(chunks, key=lambda c: len(c.page_content))
    print(f"longest chunk: id {longest.metadata['chunk_id']}, {len(longest.page_content)} characters")


    # Step 3. Embed the chunks with metadata.
    embedding_model = OpenAIEmbeddings(model=EMBEDDING_MODEL)
    embedding_dim = len(embedding_model.embed_query("test"))

    # Step 4. Store embeddings in Qdrant.
    collection_name = "concern_domain_knowledge_base"
    _prev_client = globals().get("qdrant_client")
    if _prev_client is not None:
        _prev_client.close()
    qdrant_client = QdrantClient(path=str(QDRANT_PATH))
    if not qdrant_client.collection_exists(collection_name):
        qdrant_client.create_collection(
            collection_name=collection_name,
            vectors_config=VectorParams(size=embedding_dim, distance=Distance.COSINE),
        )

    vector_store = QdrantVectorStore(
        client=qdrant_client,
        collection_name=collection_name,
        embedding=embedding_model,
    )

    # Only embed when the collection is empty — otherwise reuse what's already on disk.
    if qdrant_client.count(collection_name).count == 0:
        vector_store.add_documents(chunks)
        print(f"Embedded and stored {len(chunks)} chunks in '{collection_name}'")
    else:
        print(f"Loaded existing '{collection_name}' from disk — skipped re-embedding")

    retriever = vector_store.as_retriever(search_kwargs={"k": k})
    print(f"Retriever ready (dim={embedding_dim}, path='{QDRANT_PATH}/')")
    return retriever