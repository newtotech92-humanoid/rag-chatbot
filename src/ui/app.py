"""Optional Streamlit UI (legacy). Primary UI is the Stitch HTML at FastAPI `/`."""

from __future__ import annotations

import streamlit as st

st.set_page_config(page_title="HDFC MF FAQ Assistant", layout="centered")
st.title("HDFC Mutual Fund FAQ Assistant")
st.info("Facts-only. No investment advice.")
st.markdown(
    """
The primary UI is the **Stitch design** served by the API:

1. Start the API: `uvicorn src.api.app:app --reload`
2. Open **http://127.0.0.1:8000/**

That page loads schemes and examples from `/meta` and answers via `POST /ask`.
"""
)
