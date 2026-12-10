import streamlit as st
from api_client import check_health
from auth_ui import require_login

st.set_page_config(page_title="LearnLens", page_icon="📚", layout="wide")
tenant_id = require_login()

st.markdown(
    """
    <style>
    [class*="st-key-card_"] {
        position: relative;
        transition: transform 0.15s ease, box-shadow 0.15s ease, border-color 0.15s ease;
        cursor: pointer;
    }
    [class*="st-key-card_"]:hover {
        transform: translateY(-3px);
        box-shadow: 0 6px 18px rgba(0, 0, 0, 0.18);
        border-color: #ff4b4b;
    }

    /* Un-position every wrapper between the card and the link,
       so the overlay is sized by the card itself */
    [class*="st-key-card_"] [data-testid="stElementContainer"],
    [class*="st-key-card_"] [data-testid="stPageLink"],
    [class*="st-key-card_"] [data-testid="stPageLink"] a {
        position: static !important;
    }

    /* Invisible layer that covers the whole card and carries the link */
    [class*="st-key-card_"] [data-testid="stPageLink"] a::after {
        content: "";
        position: absolute;
        top: 0;
        left: 0;
        right: 0;
        bottom: 0;
        z-index: 10;
    }
    </style>
    """,
    unsafe_allow_html=True,
)

st.title("📚 LearnLens — Multi-Tenant Bilingual AI Study Assistant")
st.caption("Upload PDFs · Hybrid Search (EN/AR) · Grounded Chat · Summarize & Listen · Quiz · Admin Eval")

health = check_health()
if health.get("status") == "ok":
    st.success("Backend connected")
else:
    st.warning("Backend not reachable yet. Start services with `docker compose up --build`.")

st.subheader("Choose a feature")

FEATURES = [
    ("📄", "Upload Docs", "Upload English or Arabic course PDFs and index them into your knowledge base.", "pages/1_Upload_Docs.py"),
    ("🔍", "Search in Doc", "Hybrid search (BGE-M3 + BM25) with page-level citations.", "pages/2_Search_in_Doc.py"),
    ("💬", "Text with AI", "Ask questions and get grounded answers with your docs", "pages/3_Text_with_AI.py"),
    ("📝", "Summarize & Listen", "Get a structured summary and listen to it as an MP3 narration.", "pages/4_Summarize_Listen.py"),
    ("🧠", "Quiz Generator", "Generate multiple-choice quizzes from your document and get scored.", "pages/5_Quiz_Generator.py"),
]


def feature_card(col, idx, icon, title, desc, page):
    with col:
        with st.container(border=True, height=210, key=f"card_{idx}"):
            st.markdown(f"### {icon} {title}")
            st.write(desc)
            st.page_link(page, label=f"Open {title}", icon="➡️")


row1 = st.columns(3)
row2 = st.columns(3)
for idx, (col,feat)  in enumerate(zip(row1 + row2[:2], FEATURES)):
    feature_card(col, idx, *feat)
