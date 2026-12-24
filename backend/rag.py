import json
from pathlib import Path

import chromadb
import ollama

EMBED_MODEL = "nomic-embed-text"
CHAT_MODEL = "llama3.2:1b"
TOP_K = 4
CHUNK_SIZE = 800     
CHUNK_OVERLAP = 150    
EMBED_BATCH = 32      
MIN_SIMILARITY = 0.5 #ignore chunks less similar than this (0 to 1)

client = chromadb.PersistentClient(path="chroma_db")
collection = client.get_or_create_collection("documents", metadata={"hnsw:space": "cosine"})

SYSTEM_PROMPT = """You are a knowledge assistant.
Answer ONLY using the information inside the <context> tags.
If the answer is not in the context, say: "I couldn't find that in the uploaded documents."
Keep answers short and clear."""


def chunk_text(text: str) -> list[str]:
    chunks, start = [], 0
    while start < len(text):
        chunk = text[start:start + CHUNK_SIZE].strip()
        if chunk:
            chunks.append(chunk)
        start += CHUNK_SIZE - CHUNK_OVERLAP
    return chunks


def index_document(doc_id: int, name: str, pages: list[dict]) -> int:
    """Chunk, embed and store one document. Returns the number of chunks."""
    delete_document_chunks(doc_id)  # safe re-indexing: remove old chunks first

    ids, texts, metas = [], [], []
    for p in pages:
        for n, chunk in enumerate(chunk_text(p["text"])):
            ids.append(f"{doc_id}-{p['page']}-{n}")
            texts.append(chunk)
            metas.append({"doc_id": doc_id, "name": name, "page": p["page"]})

    for i in range(0, len(texts), EMBED_BATCH):
        batch = texts[i:i + EMBED_BATCH]
        vectors = ollama.embed(
            model=EMBED_MODEL, input=["search_document: " + t for t in batch]
        ).embeddings
        collection.add(
            ids=ids[i:i + EMBED_BATCH],
            documents=batch,
            embeddings=vectors,
            metadatas=metas[i:i + EMBED_BATCH],
        )
    return len(texts)


def delete_document_chunks(doc_id: int) -> None:
    collection.delete(where={"doc_id": doc_id})

def search_chunks(query: str, k: int = TOP_K) -> list[tuple[str, dict]]:
    """Retrieval only: return relevant (chunk, metadata) pairs, no LLM."""
    count = collection.count()
    if count == 0:
        return []
    q_vec = ollama.embed(model=EMBED_MODEL, input="search_query: " + query).embeddings[0]
    results = collection.query(query_embeddings=[q_vec], n_results=min(k, count))
    return [
        (c, m)
        for c, m, d in zip(results["documents"][0], results["metadatas"][0], results["distances"][0])
        if 1 - d >= MIN_SIMILARITY
    ]


def answer(question: str) -> dict:
    count = collection.count()
    if count == 0:
        return {"answer": "No documents have been uploaded yet. Upload a PDF first.", "sources": []}

    # R: retrieve
    q_vec = ollama.embed(model=EMBED_MODEL, input="search_query: " + question).embeddings[0]
    results = collection.query(query_embeddings=[q_vec], n_results=min(TOP_K, count))

    hits = [
        (c, m, d)
        for c, m, d in zip(results["documents"][0], results["metadatas"][0], results["distances"][0])
        if 1 - d >= MIN_SIMILARITY
    ]
    for c, m, d in hits:   
        print(f"  {m['name']} p.{m['page']}  similarity={1 - d:.3f}")

    if not hits:
        return {"answer": "I couldn't find that in the uploaded documents.", "sources": []}

    chunks = [c for c, _, _ in hits]
    metas = [m for _, m, _ in hits]

    # A: augment the prompt
    context = "\n\n".join(
        f"[{m['name']}, page {m['page']}]\n{c}" for c, m in zip(chunks, metas)
    )

    # G: generate
    response = ollama.chat(
        model=CHAT_MODEL,
        messages=[
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": f"<context>\n{context}\n</context>\n\nQuestion: {question}"},
        ],
        options={"temperature": 0},
    )

    sources, seen = [], set()
    for m in metas:
        key = (m["doc_id"], m["page"])
        if key not in seen:
            seen.add(key)
            sources.append({"docId": m["doc_id"], "name": m["name"], "page": m["page"]})

    return {"answer": response.message.content, "sources": sources}


def reindex_all(upload_dir: str = "uploads") -> None:
    """Index every PDF that was uploaded before RAG existed."""
    for path in Path(upload_dir).glob("*.json"):
        data = json.loads(path.read_text(encoding="utf-8"))
        n = index_document(data["id"], data["name"], data["pageTexts"])
        print(f"Indexed {data['name']}: {n} chunks")


if __name__ == "__main__":
    reindex_all()