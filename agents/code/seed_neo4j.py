"""
Knowledge-graph seeder — schema-light, idempotent, provenance-carrying.

Reads any PDF / DOCX / TXT / MD under a path, chunks it, embeds via Infinity,
upserts to Qdrant (same as ingest.py), AND asks Qwen to extract entities +
relationships per chunk. Writes those to Neo4j using MERGE so the script is
safe to re-run any number of times. Also enriches each Qdrant chunk payload
with the entity IDs that appeared in it, so the agent can later fetch a
query-scoped subgraph.

    python seed_neo4j.py /path/to/file-or-folder
    python seed_neo4j.py /path/to/file.pdf --no-vector      # skip Qdrant
    python seed_neo4j.py /path/to/file.pdf --no-graph       # skip Neo4j

Determinism: chunk id = sha1(source + chunk-index), so re-runs update in place
instead of duplicating. Entities use slugified IDs; aliases merge onto the
canonical node.
"""
import sys, os, re, json, hashlib, argparse, uuid
from pathlib import Path
from typing import List, Dict, Tuple
import httpx
from pypdf import PdfReader
from qdrant_client import QdrantClient
from qdrant_client.models import PointStruct
from neo4j import GraphDatabase

# --- Config -----------------------------------------------------------
VLLM    = "http://localhost:8000/v1"
MODEL   = "Qwen/Qwen2.5-32B-Instruct-AWQ"
TEI     = "http://localhost:8080"
QDRANT  = "http://localhost:6333"
COLL    = "docs"
NEO4J   = ("bolt://localhost:7687", "neo4j", "change_me_please")
EXTS    = {".pdf", ".docx", ".txt", ".md"}
BATCH   = 32

# Soft vocabulary — the LLM is told to prefer these but may invent new ones.
PREFERRED_LABELS = [
    "Entity", "Person", "Document", "Policy", "Standard", "Scenario",
    "Agreement", "Commitment", "Deliverable", "Event", "Topic",
]
PREFERRED_RELS = [
    "USES", "CITES", "OWNED_BY", "COMMITTED_TO", "FULFILS", "DELIVERS",
    "PART_OF", "RESPONSIBLE_FOR", "APPLIES_TO", "FROM", "AT",
]

EXTRACTION_PROMPT = f"""You are a knowledge-graph extractor. Read the passage and output STRICT JSON ONLY in this schema:

{{
  "entities": [
    {{"id": "<slug>", "label": "<label>", "name": "<display name>", "aliases": ["<other names>"]}}
  ],
  "relationships": [
    {{"from": "<entity id>", "to": "<entity id>", "type": "<REL_TYPE>"}}
  ]
}}

Rules:
- Entity IDs: lowercase snake_case, no spaces, no punctuation (e.g. "tdra", "voluntary_contribution_130k", "y_3172").
- Relationship types: UPPER_SNAKE_CASE (e.g. "USES", "COMMITTED_TO").
- Prefer these labels when they fit: {", ".join(PREFERRED_LABELS)}. Invent new ones only if nothing fits.
- Prefer these relationships when they fit: {", ".join(PREFERRED_RELS)}. Invent new ones only if nothing fits.
- Only emit relationships whose "from" and "to" are IDs you listed in "entities".
- Include aliases for anything that could be referred to by multiple names.
- Return {{"entities": [], "relationships": []}} if the passage has no substantive entities.
- Return JSON ONLY. No prose. No markdown fences.

PASSAGE:
"""

# --- Helpers ---------------------------------------------------------
def slug(s: str) -> str:
    s = re.sub(r"[^a-zA-Z0-9]+", "_", s).strip("_").lower()
    return s[:80] or "unknown"

_CHUNK_NS = uuid.UUID("6ba7b811-9dad-11d1-80b4-00c04fd430c8")  # RFC-4122 DNS namespace

def chunk_id(source: str, idx: int) -> str:
    """Deterministic UUID5 — Qdrant requires UUID or unsigned int."""
    return str(uuid.uuid5(_CHUNK_NS, f"{source}|{idx}"))

def embed(texts: List[str]) -> List[List[float]]:
    r = httpx.post(f"{TEI}/embeddings",
                   json={"model": "BAAI/bge-m3", "input": texts},
                   timeout=120)
    r.raise_for_status()
    return [d["embedding"] for d in r.json()["data"]]

def llm_extract(passage: str) -> Dict:
    r = httpx.post(f"{VLLM}/chat/completions", json={
        "model": MODEL,
        "messages": [{"role": "user", "content": EXTRACTION_PROMPT + passage}],
        "temperature": 0.0,
        "max_tokens": 800,
        "response_format": {"type": "json_object"},
    }, timeout=120)
    r.raise_for_status()
    raw = r.json()["choices"][0]["message"]["content"]
    try:
        return json.loads(raw)
    except Exception:
        # Attempt to salvage: find the first {...} block
        m = re.search(r"\{.*\}", raw, re.DOTALL)
        if m:
            try:    return json.loads(m.group(0))
            except: return {"entities": [], "relationships": []}
        return {"entities": [], "relationships": []}

# --- File loaders (same as ingest.py) --------------------------------
def read_pdf(path):  return [(i, p.extract_text() or "") for i, p in enumerate(PdfReader(path).pages, 1)]
def read_docx(path):
    from docx import Document
    return [(1, "\n".join(p.text for p in Document(path).paragraphs))]
def read_text(path):  return [(1, Path(path).read_text(encoding="utf-8", errors="ignore"))]

def load(path):
    ext = Path(path).suffix.lower()
    if ext == ".pdf":           return read_pdf(path)
    if ext == ".docx":          return read_docx(path)
    if ext in {".txt", ".md"}:  return read_text(path)
    return []

def chunk_text(text, size=900, overlap=150):
    out, i = [], 0
    while i < len(text):
        out.append(text[i:i+size]); i += size - overlap
    return out

def collect_files(root):
    p = Path(root)
    if p.is_file(): return [p]
    return sorted(f for f in p.rglob("*") if f.is_file() and f.suffix.lower() in EXTS)

# --- Neo4j write -----------------------------------------------------
NEO_CYPHER = """
UNWIND $entities AS e
MERGE (n {id: e.id})
  ON CREATE SET n:Resource, n.created_at = timestamp()
SET n.name = coalesce(e.name, n.name),
    n.last_source = $source,
    n.last_chunk = $chunk_id
WITH n, e
CALL apoc.create.addLabels(n, [e.label]) YIELD node
SET node.aliases = apoc.coll.toSet(coalesce(node.aliases, []) + coalesce(e.aliases, []))
RETURN count(node)
"""
REL_CYPHER = """
UNWIND $rels AS r
MATCH (a {id: r.from}), (b {id: r.to})
CALL apoc.merge.relationship(a, r.type, {}, {source: $source, chunk_id: $chunk_id}, b, {}) YIELD rel
RETURN count(rel)
"""

def write_graph(driver, source: str, cid: str, ents: List[Dict], rels: List[Dict]):
    # normalise ids and labels
    for e in ents:
        e["id"]    = slug(e.get("id") or e.get("name") or "unknown")
        e["label"] = (e.get("label") or "Entity").strip().replace(" ", "_") or "Entity"
        e["aliases"] = [a for a in (e.get("aliases") or []) if isinstance(a, str)]
    valid_ids = {e["id"] for e in ents}
    rels = [
        {"from": slug(r["from"]), "to": slug(r["to"]),
         "type": re.sub(r"[^A-Z0-9_]", "_", (r.get("type") or "RELATED_TO").upper()) or "RELATED_TO"}
        for r in rels
        if r.get("from") and r.get("to")
    ]
    rels = [r for r in rels if r["from"] in valid_ids and r["to"] in valid_ids]
    if not ents and not rels:
        return 0, 0
    with driver.session() as s:
        s.run(NEO_CYPHER, entities=ents, source=source, chunk_id=cid)
        if rels:
            s.run(REL_CYPHER, rels=rels, source=source, chunk_id=cid)
    return len(ents), len(rels)

# --- Qdrant write ----------------------------------------------------
def upsert_chunks(qc: QdrantClient, points: List[PointStruct]):
    if points:
        qc.upsert(collection_name=COLL, points=points)

# --- Main pipeline ---------------------------------------------------
def process_file(qc, driver, path: Path, do_vector: bool, do_graph: bool):
    pages  = load(str(path))
    chunks = []
    for pno, text in pages:
        for c in chunk_text(text):
            c = c.strip()
            if len(c) > 50:
                chunks.append((pno, c))
    if not chunks:
        print(f"  EMPTY {path}"); return (0, 0, 0)

    # Pass 1: embed + upsert to Qdrant with deterministic chunk ids
    chunk_ids = [chunk_id(str(path), i) for i in range(len(chunks))]
    total_chunks = len(chunks)
    total_ents = total_rels = 0
    entity_by_chunk: List[List[str]] = [[] for _ in chunks]

    # Pass 2: extract entities per chunk via LLM
    if do_graph:
        for i, (pno, text) in enumerate(chunks):
            data = llm_extract(text)
            ents = data.get("entities") or []
            rels = data.get("relationships") or []
            n_e, n_r = write_graph(driver, str(path), chunk_ids[i], ents, rels)
            total_ents += n_e; total_rels += n_r
            entity_by_chunk[i] = [slug(e.get("id") or e.get("name") or "") for e in ents if (e.get("id") or e.get("name"))]
            if (i+1) % 10 == 0:
                print(f"    [{i+1}/{total_chunks}] +{n_e} ents / +{n_r} rels")

    # Pass 3: upsert into Qdrant (with entity_ids payload if we extracted them)
    if do_vector:
        for start in range(0, len(chunks), BATCH):
            batch     = chunks[start:start+BATCH]
            ids       = chunk_ids[start:start+BATCH]
            ent_lists = entity_by_chunk[start:start+BATCH]
            vecs      = embed([c for _, c in batch])
            pts = [
                PointStruct(
                    id=cid,
                    vector=v,
                    payload={
                        "source": str(path),
                        "file":   path.name,
                        "folder": str(path.parent),
                        "page":   p,
                        "text":   c,
                        "entity_ids": ents,
                    },
                )
                for cid, v, (p, c), ents in zip(ids, vecs, batch, ent_lists)
            ]
            upsert_chunks(qc, pts)

    return (total_chunks, total_ents, total_rels)

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("path")
    ap.add_argument("--no-vector", action="store_true")
    ap.add_argument("--no-graph",  action="store_true")
    args = ap.parse_args()

    files = collect_files(args.path)
    print(f"Found {len(files)} files under {args.path}")

    qc     = QdrantClient(url=QDRANT)
    driver = GraphDatabase.driver(NEO4J[0], auth=(NEO4J[1], NEO4J[2]))

    T_c = T_e = T_r = 0
    for i, f in enumerate(files, 1):
        print(f"[{i}/{len(files)}] {f.name}")
        try:
            c, e, r = process_file(qc, driver,
                                   f,
                                   do_vector=not args.no_vector,
                                   do_graph=not args.no_graph)
            T_c += c; T_e += e; T_r += r
            print(f"    {c} chunks, {e} entities, {r} relationships")
        except Exception as ex:
            print(f"    ERROR {ex}")

    driver.close()
    print(f"\nTotals: {T_c} chunks, {T_e} entities, {T_r} relationships across {len(files)} files")

if __name__ == "__main__":
    main()
