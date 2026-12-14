"""
Backfill `entity_ids` into existing Qdrant point payloads.

Qdrant was populated by ingest.py (no entities) before seed_neo4j.py came in.
This script walks every point, re-runs the same LLM extraction on the chunk
text, and sets the payload field `entity_ids` in place — no re-embed, no
Neo4j write. Safe to re-run.

    python backfill_entity_ids.py            # whole collection
    python backfill_entity_ids.py --limit 500   # first 500 only (for a test)
"""
import re, json, argparse
import httpx
from qdrant_client import QdrantClient
from qdrant_client.models import PayloadSelector

VLLM   = "http://localhost:8000/v1"
MODEL  = "Qwen/Qwen2.5-32B-Instruct-AWQ"
QDRANT = "http://localhost:6333"
COLL   = "docs"
BATCH  = 64

PROMPT = """You extract entity IDs from a passage. Output STRICT JSON ONLY:
{"entity_ids": ["<slug>", ...]}
Rules: lowercase snake_case, no spaces/punctuation, each ID names ONE substantive entity (org, person, standard, agreement, scenario, deliverable, event, policy). Max 15 IDs. Return {"entity_ids":[]} if the passage has no substantive entities. JSON ONLY.

PASSAGE:
"""

def slug(s):
    return re.sub(r"[^a-zA-Z0-9]+", "_", s).strip("_").lower()[:80] or "unknown"

def extract(text):
    try:
        r = httpx.post(f"{VLLM}/chat/completions", json={
            "model": MODEL,
            "messages": [{"role": "user", "content": PROMPT + text}],
            "temperature": 0.0, "max_tokens": 300,
            "response_format": {"type": "json_object"},
        }, timeout=60)
        r.raise_for_status()
        raw = r.json()["choices"][0]["message"]["content"]
        m   = re.search(r"\{.*\}", raw, re.DOTALL)
        if not m: return []
        data = json.loads(m.group(0))
        ids  = data.get("entity_ids") or []
        return [slug(x) for x in ids if isinstance(x, str) and x.strip()][:15]
    except Exception:
        return []

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int, default=0, help="Stop after N points (0 = all)")
    ap.add_argument("--skip-tagged", action="store_true",
                    help="Skip points that already have entity_ids")
    args = ap.parse_args()

    qc = QdrantClient(url=QDRANT)
    offset = None
    seen = updated = skipped = 0
    while True:
        batch, offset = qc.scroll(
            collection_name=COLL,
            limit=BATCH,
            offset=offset,
            with_payload=True,
            with_vectors=False,
        )
        if not batch:
            break
        for pt in batch:
            seen += 1
            payload = pt.payload or {}
            if args.skip_tagged and payload.get("entity_ids"):
                skipped += 1
                continue
            text = payload.get("text", "")
            if len(text) < 50:
                continue
            ids = extract(text)
            # set_payload merges — only the one field is updated
            qc.set_payload(
                collection_name=COLL,
                payload={"entity_ids": ids},
                points=[pt.id],
            )
            updated += 1
            if updated % 25 == 0:
                print(f"  updated {updated}/{seen}  (last: {len(ids)} ids)")
            if args.limit and seen >= args.limit:
                break
        if args.limit and seen >= args.limit:
            break
        if offset is None:
            break

    print(f"\nDone. Seen {seen}, updated {updated}, skipped {skipped}.")

if __name__ == "__main__":
    main()
