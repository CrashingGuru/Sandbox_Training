"""
LangGraph RAG agent: Qdrant retrieve -> vLLM answer.
    python agent.py "Your question here"

Services expected (from the sandbox-stack docker-compose):
  vLLM     : http://localhost:8000/v1   (Qwen 2.5 7B AWQ)
  Infinity : http://localhost:8080      (BGE-M3 embeddings)
  Qdrant   : http://localhost:6333      (collection 'docs')
Neo4j is in the stack but not used yet by this agent.
"""
import sys, httpx
from typing import TypedDict, List
from langgraph.graph import StateGraph, END
from langchain_openai import ChatOpenAI
from qdrant_client import QdrantClient

VLLM   = "http://localhost:8000/v1"
TEI    = "http://localhost:8080"
QDRANT = "http://localhost:6333"
MODEL  = "Qwen/Qwen2.5-32B-Instruct-AWQ"
COLL   = "docs"

llm = ChatOpenAI(
    base_url=VLLM,
    api_key="not-used",
    model=MODEL,
    temperature=0.2,
    max_tokens=500,
)
qc = QdrantClient(url=QDRANT)

def embed(texts: List[str]) -> List[List[float]]:
    r = httpx.post(
        f"{TEI}/embeddings",
        json={"model": "BAAI/bge-m3", "input": texts},
        timeout=60,
    )
    r.raise_for_status()
    return [d["embedding"] for d in r.json()["data"]]

class S(TypedDict):
    question:    str
    context:     str
    answer:      str
    k:           int
    entity_ids:  list

def retrieve(state: S) -> S:
    k = state.get("k", 5)
    try:
        vec = embed([state["question"]])[0]
        res = qc.query_points(
            collection_name=COLL,
            query=vec,
            limit=k,
            with_payload=True,
        )
        state["context"] = "\n\n---\n\n".join(
            f"[p.{p.payload.get('page','?')}] {p.payload.get('text','')}"
            for p in res.points
        )
        # Collect entity IDs mentioned across the retrieved chunks,
        # so the UI can fetch a query-scoped subgraph from Neo4j.
        ids = []
        for p in res.points:
            ids.extend(p.payload.get("entity_ids") or [])
        # dedupe preserving order
        seen = set(); dedup = []
        for x in ids:
            if x and x not in seen:
                seen.add(x); dedup.append(x)
        state["entity_ids"] = dedup
    except Exception as e:
        state["context"]    = f"(no vector hits: {e})"
        state["entity_ids"] = []
    return state

def answer(state: S) -> S:
    prompt = (
        "You are an ITU/TDRA analyst. Answer the question using ONLY the "
        "context below. Cite page numbers like [p.N]. If the context is "
        "empty or unrelated, say so.\n\n"
        f"CONTEXT:\n{state['context']}\n\n"
        f"QUESTION: {state['question']}\n\nANSWER:"
    )
    state["answer"] = llm.invoke(prompt).content
    return state

g = StateGraph(S)
g.add_node("retrieve", retrieve)
g.add_node("answer", answer)
g.set_entry_point("retrieve")
g.add_edge("retrieve", "answer")
g.add_edge("answer", END)
app = g.compile()

if __name__ == "__main__":
    q = " ".join(sys.argv[1:]) or "Summarise scenario FM-3 in two sentences."
    out = app.invoke({"question": q, "context": "", "answer": "", "k": 5, "entity_ids": []})
    print("\n=== ANSWER ===\n")
    print(out["answer"])
    print("\n=== TOP CONTEXT (first 400 chars) ===\n")
    print(out["context"][:400])
