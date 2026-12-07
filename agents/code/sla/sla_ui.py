"""
Streamlit tab for the SLA generator.

Usage from the main ui.py:
    from sla_ui import render as sla_tab
    tab1, tab2 = st.tabs(["Policy Analyst", "SLA Generator"])
    with tab2: sla_tab()

Or standalone:
    streamlit run sla_ui.py
"""
import streamlit as st
from pathlib import Path

from sla_facts import SLAFacts, ROUNDS, is_complete
from sla_agent import opening_message, next_prompt, extract_facts, summarise
from fill_template import fill, DEFAULT_TEMPLATE, DEFAULT_OUTPUT_DIR


def _init_state():
    s = st.session_state
    if "sla_facts" not in s:   s.sla_facts = SLAFacts()
    if "sla_round" not in s:   s.sla_round = 0
    if "sla_chat"  not in s:   s.sla_chat  = [{"role": "assistant", "content": opening_message()}]
    if "sla_generated_path" not in s: s.sla_generated_path = None


def render():
    _init_state()
    s = st.session_state

    col_l, col_r = st.columns([3, 1])

    # ---- Left: chat ----
    with col_l:
        st.subheader("SLA Generator")
        st.caption("Interactive drafting of a Service Level Agreement. Qwen 32B on local vLLM.")

        for m in s.sla_chat:
            with st.chat_message(m["role"]):
                st.markdown(m["content"])

        user_msg = st.chat_input("Your reply (or 'skip' / 'use defaults' / 'review' / 'generate')")
        if user_msg:
            s.sla_chat.append({"role": "user", "content": user_msg})
            low = user_msg.strip().lower()

            # Command shortcuts
            if low == "review":
                summary = summarise(s.sla_facts)
                s.sla_chat.append({"role": "assistant", "content": "**Review summary**\n\n" + summary})
                st.rerun()

            if low == "generate":
                if not is_complete(s.sla_facts):
                    s.sla_chat.append({"role": "assistant",
                        "content": "Not all required fields are set — say 'review' to see what's missing, "
                                   "or continue the rounds."})
                else:
                    out = fill(s.sla_facts)
                    s.sla_generated_path = out
                    s.sla_chat.append({"role": "assistant",
                        "content": f"Generated: `{out}`. Use the download button on the right."})
                st.rerun()

            # Normal path: extract + advance
            s.sla_facts = extract_facts(user_msg, s.sla_facts, s.sla_round)

            # Decide whether to advance rounds (heuristic: user says 'next' or 'move on' or 'ready')
            if any(x in low for x in ["next", "move on", "ready", "advance"]):
                s.sla_round = min(s.sla_round + 1, len(ROUNDS))

            # Assistant replies
            reply = next_prompt(s.sla_facts, s.sla_round, user_msg)
            s.sla_chat.append({"role": "assistant", "content": reply})
            st.rerun()

    # ---- Right: progress + facts + download ----
    with col_r:
        st.subheader("Progress")
        for i, (key, _) in enumerate(ROUNDS):
            mark = "✓" if i < s.sla_round else ("→" if i == s.sla_round else "○")
            st.write(f"{mark}  {i+1}. {key}")

        st.divider()
        st.subheader("Facts collected")
        with st.expander("Show raw"):
            st.json(s.sla_facts.model_dump())

        st.divider()
        if s.sla_generated_path and Path(s.sla_generated_path).exists():
            with open(s.sla_generated_path, "rb") as fh:
                st.download_button(
                    "Download SLA.docx",
                    fh.read(),
                    file_name=Path(s.sla_generated_path).name,
                    mime="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                )
            st.caption(f"Saved on box: {s.sla_generated_path}")

        st.divider()
        if st.button("Reset conversation"):
            for k in ["sla_facts", "sla_round", "sla_chat", "sla_generated_path"]:
                s.pop(k, None)
            st.rerun()


# Standalone runner
if __name__ == "__main__":
    st.set_page_config(page_title="SLA Generator", layout="wide")
    render()
