"""
Streamlit officer console for the UAE sandbox RAG agent.

Run:
    streamlit run ui.py

Uses the LangGraph app from agent.py for Qdrant + vLLM, and queries Neo4j
for a query-scoped subgraph rendered with pyvis.

Install deps once:
    pip install streamlit pyvis neo4j
"""
import time, tempfile
import streamlit as st
import streamlit.components.v1 as components
from pyvis.network import Network
from neo4j import GraphDatabase

from agent import app, qc, MODEL, COLL

NEO4J_URI  = "bolt://localhost:7687"
NEO4J_AUTH = ("neo4j", "change_me_please")

st.set_page_config(
    page_title="UAE Sandbox — Policy Analyst",
    page_icon="🇦🇪",
    layout="wide",
)

st.title("UAE Sandbox — Policy Analyst")
st.caption(f"RAG over Qdrant + Neo4j • {MODEL} • local on RTX 5080")

# -------- Neo4j helpers --------
@st.cache_resource
def neo_driver():
    return GraphDatabase.driver(NEO4J_URI, auth=NEO4J_AUTH)

def fetch_subgraph(entity_ids, hops=1, limit=80):
    """Return (nodes, rels) for the 1-hop neighbourhood of the given entities."""
    if not entity_ids:
        return [], []
    cy = """
    MATCH (n) WHERE n.id IN $ids
    OPTIONAL MATCH (n)-[r*1..$hops]-(m)
    WITH collect(DISTINCT n) + collect(DISTINCT m) AS all_nodes,
         collect(DISTINCT r) AS all_rels
    RETURN all_nodes AS nodes, all_rels AS rels
    """
    with neo_driver().session() as s:
        res = s.run(cy, ids=entity_ids, hops=hops).single()
        if not res:
            return [], []
        nodes = [n for n in res["nodes"] if n is not None]
        # flatten list-of-lists of rels from the variable-length match
        rels = []
        for rlist in res["rels"]:
            if rlist is None: continue
            rels.extend(rlist if isinstance(rlist, list) else [rlist])
        # dedupe
        nodes = {n.element_id: n for n in nodes}
        rels  = {r.element_id: r for r in rels}
        return list(nodes.values())[:limit], list(rels.values())[: limit * 2]

LABEL_COLOURS = {
    "Entity": "#4CAF50", "Person": "#FFC107", "Document": "#9C27B0",
    "Policy": "#3F51B5", "Standard": "#2196F3", "Scenario": "#00BCD4",
    "Agreement": "#FF5722", "Commitment": "#E91E63", "Deliverable": "#FF9800",
    "Event": "#673AB7", "Topic": "#607D8B",
}

def render_subgraph(nodes, rels) -> str:
    net = Network(height="500px", width="100%",
                  bgcolor="#1e1e1e", font_color="white", directed=True)
    net.barnes_hut()
    for n in nodes:
        labels = [l for l in n.labels if l != "Resource"]
        label  = labels[0] if labels else "Entity"
        color  = LABEL_COLOURS.get(label, "#90A4AE")
        display = n.get("name") or n.get("id") or "?"
        title   = f"{label}\nid: {n.get('id')}\nname: {n.get('name')}\nsource: {n.get('last_source','')}"
        net.add_node(n.element_id, label=display, title=title, color=color)
    for r in rels:
        try:
            net.add_edge(r.start_node.element_id, r.end_node.element_id,
                         label=r.type, arrows="to")
        except Exception:
            pass
    with tempfile.NamedTemporaryFile(suffix=".html", delete=False, mode="w") as f:
        net.write_html(f.name, notebook=False)
        return open(f.name).read()

# -------- Sidebar --------
with st.sidebar:
    st.subheader("Collection")
    try:
        info = qc.get_collection(COLL)
        st.metric("Indexed chunks", info.points_count)
    except Exception as e:
        st.error(f"Qdrant: {e}")

    try:
        with neo_driver().session() as s:
            n = s.run("MATCH (n) RETURN count(n) AS c").single()["c"]
            r = s.run("MATCH ()-[r]->() RETURN count(r) AS c").single()["c"]
        c1, c2 = st.columns(2)
        c1.metric("KG nodes", n)
        c2.metric("KG rels",  r)
    except Exception as e:
        st.warning(f"Neo4j: {e}")

    st.subheader("History")
    if "history" not in st.session_state:
        st.session_state.history = []
    for i, h in enumerate(reversed(st.session_state.history[-10:])):
        if st.button(h["q"][:50], key=f"h{i}"):
            st.session_state.replay = h["q"]
    if st.button("Clear history"):
        st.session_state.history = []
        st.rerun()

# -------- Input --------
default = st.session_state.pop("replay", "")
q = st.text_area("Ask a question", value=default, height=80,
                 placeholder="e.g. What did TDRA commit to under the VC?")

col1, col2 = st.columns([1, 5])
with col1:
    go = st.button("Ask", type="primary", use_container_width=True)
with col2:
    k = st.slider("Top-K sources", 3, 15, 5, label_visibility="collapsed")

# -------- Run --------
if go and q.strip():
    t0 = time.time()
    with st.spinner("Retrieving + generating..."):
        out = app.invoke({
            "question": q.strip(), "context": "", "answer": "",
            "k": int(k), "entity_ids": [],
        })
    dt = time.time() - t0
    st.session_state.history.append({"q": q.strip(), "a": out["answer"]})
    st.success(f"Answered in {dt:.1f}s")

    st.subheader("Answer")
    st.markdown(out["answer"])

    with st.expander(f"Sources ({len(out['context'].split('---'))} chunks)"):
        for block in out["context"].split("\n\n---\n\n"):
            st.markdown(f"> {block}")

    with st.expander(f"Graph view ({len(out.get('entity_ids') or [])} entities from retrieval)"):
        ids = out.get("entity_ids") or []
        if not ids:
            st.info("No graph entities referenced in this answer yet. "
                    "Run `seed_neo4j.py` on your PDFs to populate Neo4j and enrich Qdrant payloads.")
        else:
            nodes, rels = fetch_subgraph(ids, hops=1)
            if not nodes:
                st.info(f"Entities {ids} not yet in Neo4j — try re-running seed_neo4j.py.")
            else:
                st.caption(f"Sub-graph: {len(nodes)} nodes, {len(rels)} edges  "
                           f"(seed IDs: {', '.join(ids[:8])}{'…' if len(ids)>8 else ''})")
                components.html(render_subgraph(nodes, rels), height=520, scrolling=False)

elif go:
    st.warning("Type a question first.")

st.divider()
st.caption("Services: vLLM (8000) · Infinity BGE-M3 (8080) · Qdrant (6333) · Neo4j (7474/7687)")
