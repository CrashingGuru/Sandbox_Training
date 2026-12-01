"""
Bootstrap the Qdrant 'docs' collection for the UAE sandbox.
Run once on the RTX 5080 box after the docker-compose stack is up.
    python bootstrap_qdrant.py
"""
from qdrant_client import QdrantClient
from qdrant_client.models import Distance, VectorParams

QDRANT = "http://localhost:6333"
COLL   = "docs"
DIM    = 1024  # BGE-M3

qc = QdrantClient(url=QDRANT)

if qc.collection_exists(COLL):
    print(f"Collection '{COLL}' already exists.")
else:
    qc.create_collection(
        collection_name=COLL,
        vectors_config=VectorParams(size=DIM, distance=Distance.COSINE),
    )
    print(f"Created collection '{COLL}' ({DIM}-dim, cosine).")

print(qc.get_collection(COLL))
