import streamlit as st
from api_client import list_documents, search_in_doc

st.set_page_config(page_title="Search in Doc — LearnLens", page_icon="🔍", layout="wide")
st.title("🔍 Search in Doc (Hybrid EN/AR)")

tenant_id = st.sidebar.selectbox("Active Tenant (Week 1 Demo)", ["demo-tenant-a", "demo-tenant-b"])

doc_options = {"All documents": None}
try:
    for d in list_documents(tenant_id=tenant_id):
        if d["status"] == "ready":
            doc_options[f"{d['filename']} ({d['page_count']}p)"] = d["id"]
except Exception:
    pass

selected_label = st.selectbox("Filter by document", list(doc_options.keys()))
query = st.text_input("Ask a question or enter keywords (English or Arabic):")
top_k = st.slider("Top results", min_value=1, max_value=10, value=5)

if st.button("Search", type="primary") and query.strip():
    with st.spinner("Running hybrid search (BGE-M3 + BM25 + RRF)..."):
        try:
            res = search_in_doc(
                query=query,
                tenant_id=tenant_id,
                doc_id=doc_options[selected_label],
                top_k=top_k,
            )
            hits = res.get("hits", [])
            if not hits:
                st.info("No matching passages found.")
            for i, hit in enumerate(hits, start=1):
                with st.container(border=True):
                    st.markdown(
                        f"**#{i} — {hit['filename']} · Page {hit['page']}** "
                        f"*(score: `{hit['score']:.4f}`)*"
                    )
                    st.write(hit["snippet"])
        except Exception as exc:
            st.error(f"Search failed: {exc}")
