"""
Streamlit officer console for the UAE sandbox RAG agent.

Run:
    streamlit run ui.py --server.address 0.0.0.0 --server.port 8501

Then open from your Mac over Tailscale:
    http://<box-tailscale-ip>:8501

Uses the same LangGraph app from agent.py.
"""
import time
import streamlit as st
from qdrant_client import QdrantClient
from agent import app, qc, embed, MODEL, COLL

st.set_page_config(
    page_title="UAE Sandbox — Policy Analyst",
    page_icon="🇦🇪",
    layout="wide",
)

st.title("UAE Sandbox — Policy Analyst")
st.caption(f"RAG over Qdrant • {MODEL} • local on RTX 5080")

# --- Sidebar ---
with st.sidebar:
    st.subheader("Collection")
    try:
        info = qc.get_collection(COLL)
        st.metric("Indexed chunks", info.points_count)
    except Exception as e:
        st.error(f"Qdrant: {e}")

    st.subheader("History")
    if "history" not in st.session_state:
        st.session_state.history = []
    for i, h in enumerate(reversed(st.session_state.history[-10:])):
        if st.button(h["q"][:50], key=f"h{i}"):
            st.session_state.replay = h["q"]

    if st.button("Clear history"):
        st.session_state.history = []
        st.rerun()

# --- Input ---
default = st.session_state.pop("replay", "")
q = st.text_area("Ask a question", value=default, height=80,
                 placeholder="e.g. Compare the UAE AI strategy with the governance guidelines")

col1, col2 = st.columns([1, 5])
with col1:
    go = st.button("Ask", type="primary", use_container_width=True)
with col2:
    k = st.slider("Top-K sources", 3, 15, 5, label_visibility="collapsed")

# --- Run ---
if go and q.strip():
    t0 = time.time()
    with st.spinner("Retrieving + generating..."):
        out = app.invoke({"question": q.strip(), "context": "", "answer": "","k":int(k)})
    dt = time.time() - t0

    st.session_state.history.append({"q": q.strip(), "a": out["answer"]})

    st.success(f"Answered in {dt:.1f}s")

    st.subheader("Answer")
    st.markdown(out["answer"])

    with st.expander(f"Sources ({len(out['context'].split('---'))} chunks)"):
        for block in out["context"].split("\n\n---\n\n"):
            st.markdown(f"> {block}")

elif go:
    st.warning("Type a question first.")

st.divider()
st.caption("Services: vLLM (8000) · Infinity BGE-M3 (8080) · Qdrant (6333) · Neo4j (7474)")
