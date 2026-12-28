"""Streamlit chat UI. Usage: streamlit run app/main.py

Runs the pipeline in-process, or calls the API when API_URL is set (docker-compose).
"""

import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import requests  # noqa: E402
import streamlit as st  # noqa: E402

API_URL = os.getenv("API_URL", "").rstrip("/")

EXAMPLES = [
    "Are Kubernetes Secrets encrypted by default?",
    "What is the difference between a Role and a ClusterRole?",
    "What happens when a pod has no NetworkPolicy selecting it?",
    "What is the capital of France?",
]


@st.cache_resource(show_spinner="Loading models and index (first run takes a minute)...")
def local_pipeline():
    # Hosted deployments keep settings in Streamlit secrets; config.py reads env vars.
    try:
        for key, value in st.secrets.items():
            if isinstance(value, str):
                os.environ.setdefault(key, value)
    except FileNotFoundError:  # no secrets.toml: local run
        pass

    from config import get_settings
    from generation.pipeline import create_pipeline

    return create_pipeline(get_settings(), build_if_missing=True)


def ask(question: str) -> dict:
    if not API_URL:
        return local_pipeline().ask(question).to_dict()
    response = requests.post(f"{API_URL}/ask", json={"question": question}, timeout=300)
    if not response.ok:
        raise RuntimeError(response.json().get("detail", response.reason))
    return response.json()


def render(result: dict) -> None:
    if not result["answered"]:
        st.warning(result["answer"])
    else:
        st.markdown(result["answer"])
        if result["reason"] == "uncited":
            st.error("The model did not cite a source. Verify this answer before relying on it.")
    st.caption(f"Best match similarity {result['top_score']:.2f} · {result['generator']}")
    if not result["citations"]:
        return
    st.markdown("**Sources**" if result["answered"] else "**Closest passages (not used)**")
    for source in result["citations"]:
        location = f"page {source['page']}" if source["page"] else source["section"]
        marker = "✅ " if source["cited"] else ""
        with st.expander(f"{marker}[{source['number']}] {source['filename']} · {location}"):
            st.caption(f"Similarity {source['score']:.2f}")
            if source["url"]:
                st.markdown(f"[Open original page]({source['url']})")
            st.text(source["text"])


st.set_page_config(page_title="Kubernetes Security Q&A", page_icon="🔎")
st.title("Kubernetes Security Q&A")
st.caption("Answers from 21 official documentation pages, with the passages they came from.")

history = st.session_state.setdefault("history", [])
with st.sidebar:
    st.subheader("Try asking")
    picked = None
    for example in EXAMPLES:
        if st.button(example, use_container_width=True):
            picked = example

for past in history:
    with st.chat_message("user"):
        st.write(past["question"])
    with st.chat_message("assistant"):
        render(past)

question = st.chat_input("Ask about RBAC, Secrets, network policies, admission control...")
question = question or picked
if question:
    with st.chat_message("user"):
        st.write(question)
    with st.chat_message("assistant"):
        try:
            with st.spinner("Searching the documents..."):
                result = ask(question)
        except Exception as exc:  # UI boundary: show a message, not a traceback
            st.error(f"Could not answer: {exc}")
        else:
            history.append(result)
            render(result)
