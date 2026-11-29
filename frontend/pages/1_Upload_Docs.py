import streamlit as st
from api_client import upload_pdf, list_documents

st.set_page_config(page_title="Upload Docs — LearnLens", page_icon="📄", layout="wide")
st.title("📄 Upload Course PDFs")

tenant_id = st.sidebar.selectbox("Active Tenant (Week 1 Demo)", ["demo-tenant-a", "demo-tenant-b"])

uploaded = st.file_uploader("Choose a text-based PDF (English or Arabic)", type=["pdf"])
if uploaded and st.button("Upload & Index", type="primary"):
    with st.spinner("Extracting pages, chunking, and indexing with BGE-M3 + BM25..."):
        try:
            doc = upload_pdf(uploaded.getvalue(), uploaded.name, tenant_id=tenant_id)
            st.success(f"Indexed **{doc['filename']}** ({doc['page_count']} pages) — status: `{doc['status']}`")
        except Exception as exc:
            st.error(f"Upload failed: {exc}")

st.subheader("Indexed Documents")
try:
    docs = list_documents(tenant_id=tenant_id)
    if not docs:
        st.info("No documents uploaded for this tenant yet.")
    else:
        st.dataframe(docs, use_container_width=True)
except Exception as exc:
    st.warning(f"Could not fetch documents: {exc}")
