import streamlit as st
from api_client import upload_pdf, list_documents, delete_document
from auth_ui import require_login

st.set_page_config(page_title="Upload Docs — LearnLens", page_icon="📄", layout="wide")
st.title("📄 Upload Course PDFs")

tenant_id = require_login()

uploaded = st.file_uploader("Choose a text-based PDF (English or Arabic)", type=["pdf"])
if uploaded and st.button("Upload & Index", type="primary"):
    with st.spinner("Extracting pages, chunking, and indexing with BGE-M3 + BM25..."):
        try:
            doc = upload_pdf(uploaded.getvalue(), uploaded.name, tenant_id=tenant_id)
            st.success(f"Indexed **{doc['filename']}** ({doc['page_count']} pages) — status: `{doc['status']}`")
        except Exception as exc:
            st.error(f"Upload failed: {exc}")

st.subheader("My Documents")
try:
    docs = list_documents(tenant_id=tenant_id)
    if not docs:
        st.info("You haven't uploaded any documents yet.")
    for d in docs:
        c1, c2, c3, c4 = st.columns([5, 1, 2, 2])
        c1.write(f"📄 {d['filename']}")
        c2.write(f"{d['page_count']}p")
        c3.write(d["status"])
        if c4.button("🗑️ Delete", key=f"del_{d['id']}"):
            st.session_state["confirm_delete"] = d["id"]
        if st.session_state.get("confirm_delete") == d["id"]:
            st.warning(f"Delete **{d['filename']}** and all its indexed data? This cannot be undone.")
            y, n = st.columns(2)
            if y.button("Yes, delete", key=f"yes_{d['id']}", type="primary"):
                try:
                    delete_document(d["id"])
                    st.session_state.pop("confirm_delete", None)
                    st.rerun()
                except Exception as exc:
                    st.error(f"Delete failed: {exc}")
            if n.button("Cancel", key=f"no_{d['id']}"):
                st.session_state.pop("confirm_delete", None)
                st.rerun()
except Exception as exc:
    st.warning(f"Could not fetch documents: {exc}")
