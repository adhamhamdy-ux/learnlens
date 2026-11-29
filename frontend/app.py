import streamlit as st
from api_client import check_health

st.set_page_config(page_title="LearnLens", page_icon="📚", layout="wide")

st.title("📚 LearnLens — Multi-Tenant Bilingual AI Study Assistant")
st.caption("Upload PDFs · Hybrid Search (EN/AR) · Grounded Chat · Summarize & Listen · Quiz · Admin Eval")

health = check_health()
if health.get("status") == "ok":
    st.success("Backend connected")
else:
    st.warning("Backend not reachable yet. Start services with `docker compose up --build`.")
