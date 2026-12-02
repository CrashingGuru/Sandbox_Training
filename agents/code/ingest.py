"""
Ingest all PDFs (and optionally .docx / .txt / .md) under a folder, recursively:
    python ingest.py /path/to/folder
    python ingest.py /path/to/single.pdf   # single file still works

Chunks ~900 chars with 150 overlap, embeds via Infinity (BGE-M3),
upserts to Qdrant 'docs' collection with source+folder+page payload.
"""
import sys, uuid, httpx
from pathlib import Path
from pypdf import PdfReader
from qdrant_client import QdrantClient
from qdrant_client.models import PointStruct

TEI    = "http://localhost:8080"
QDRANT = "http://localhost:6333"
COLL   = "docs"
BATCH  = 32
EXTS   = {".pdf", ".docx", ".txt", ".md"}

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

def read_pdf(path):
    pages = []
    for pno, page in enumerate(PdfReader(path).pages, 1):
        pages.append((pno, page.extract_text() or ""))
    return pages

def read_docx(path):
    from docx import Document  # pip install python-docx
    doc = Document(path)
    text = "\n".join(p.text for p in doc.paragraphs)
    return [(1, text)]

def read_text(path):
    return [(1, Path(path).read_text(encoding="utf-8", errors="ignore"))]

def load(path):
    ext = Path(path).suffix.lower()
    if ext == ".pdf":           return read_pdf(path)
    if ext == ".docx":          return read_docx(path)
    if ext in {".txt", ".md"}:  return read_text(path)
    return []

def collect_files(root):
    p = Path(root)
    if p.is_file():
        return [p]
    return sorted(
        f for f in p.rglob("*")
        if f.is_file() and f.suffix.lower() in EXTS
    )

def ingest_file(qc, path):
    try:
        pages = load(str(path))
    except Exception as e:
        print(f"  SKIP {path}: {e}")
        return 0

    chunks = []
    for pno, text in pages:
        for c in chunk(text):
            c = c.strip()
            if len(c) > 50:
                chunks.append((pno, c))
    if not chunks:
        print(f"  EMPTY {path}")
        return 0

    for i in range(0, len(chunks), BATCH):
        batch  = chunks[i:i + BATCH]
        vecs   = embed([c for _, c in batch])
        points = [
            PointStruct(
                id=str(uuid.uuid4()),
                vector=v,
                payload={
                    "source": str(path),
                    "file":   path.name,
                    "folder": str(path.parent),
                    "page":   p,
                    "text":   c,
                },
            )
            for v, (p, c) in zip(vecs, batch)
        ]
        qc.upsert(collection_name=COLL, points=points)
    return len(chunks)

def main(root):
    files = collect_files(root)
    print(f"Found {len(files)} files under {root}")
    qc = QdrantClient(url=QDRANT)
    total = 0
    for i, f in enumerate(files, 1):
        n = ingest_file(qc, f)
        total += n
        print(f"[{i}/{len(files)}] {f.name}: {n} chunks")
    print(f"\nTotal chunks ingested: {total}")

if __name__ == "__main__":
    if len(sys.argv) < 2:
        sys.exit("usage: python ingest.py /path/to/file-or-folder")
    main(sys.argv[1])
