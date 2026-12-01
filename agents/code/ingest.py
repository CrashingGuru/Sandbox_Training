"""
Ingest a PDF into Qdrant:
    python ingest.py /path/to/file.pdf

Chunks ~900 chars with 150 overlap, embeds via Infinity (BGE-M3),
upserts to the 'docs' collection with page + source payload.
"""
import sys, uuid, httpx
from pypdf import PdfReader
from qdrant_client import QdrantClient
from qdrant_client.models import PointStruct

TEI    = "http://localhost:8080"
QDRANT = "http://localhost:6333"
COLL   = "docs"
BATCH  = 32

def embed(texts):
    r = httpx.post(
        f"{TEI}/embeddings",
        json={"model": "BAAI/bge-m3", "input": texts},
        timeout=120,
    )
    r.raise_for_status()
    return [d["embedding"] for d in r.json()["data"]]

def chunk(text, size=900, overlap=150):
    out, i = [], 0
    while i < len(text):
        out.append(text[i:i + size])
        i += size - overlap
    return out

def main(pdf_path):
    reader = PdfReader(pdf_path)
    pages  = [p.extract_text() or "" for p in reader.pages]

    chunks = []
    for pno, text in enumerate(pages, 1):
        for c in chunk(text):
            c = c.strip()
            if len(c) > 50:
                chunks.append((pno, c))
    print(f"{len(chunks)} chunks from {pdf_path}")

    qc = QdrantClient(url=QDRANT)
    for i in range(0, len(chunks), BATCH):
        batch  = chunks[i:i + BATCH]
        vecs   = embed([c for _, c in batch])
        points = [
            PointStruct(
                id=str(uuid.uuid4()),
                vector=v,
                payload={"source": pdf_path, "page": p, "text": c},
            )
            for v, (p, c) in zip(vecs, batch)
        ]
        qc.upsert(collection_name=COLL, points=points)
        print(f"  upserted {i + len(batch)}/{len(chunks)}")

if __name__ == "__main__":
    if len(sys.argv) < 2:
        sys.exit("usage: python ingest.py /path/to/file.pdf")
    main(sys.argv[1])
