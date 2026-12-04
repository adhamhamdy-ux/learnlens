import streamlit as st
from api_client import list_documents, summarize_doc, fetch_audio

st.set_page_config(page_title="Summarize & Listen — LearnLens", page_icon="📝", layout="wide")
st.title("📝 Summarize & Listen")

tenant_id = st.sidebar.selectbox("Active Tenant", ["demo-tenant-a", "demo-tenant-b"])

ready_docs = {}
try:
    for d in list_documents(tenant_id=tenant_id):
        if d["status"] == "ready":
            ready_docs[f"{d['filename']} ({d['page_count']}p)"] = d["id"]
except Exception as exc:
    st.warning(f"Could not load documents: {exc}")

if not ready_docs:
    st.info("Upload and index at least one PDF first.")
    st.stop()

col1, col2, col3 = st.columns(3)
with col1:
    doc_label = st.selectbox("Select document", list(ready_docs.keys()))
with col2:
    length = st.selectbox("Summary length", ["short", "medium", "detailed"], index=1)
with col3:
    language = st.selectbox("Output language", ["en", "ar"], format_func=lambda x: "English" if x == "en" else "Arabic")

narrate = st.checkbox("Generate MP3 audio narration (Listen)", value=True)

if st.button("Summarize", type="primary"):
    with st.spinner("Running map-reduce summarization..."):
        try:
            res = summarize_doc(
                doc_id=ready_docs[doc_label],
                tenant_id=tenant_id,
                length=length,
                language=language,
                narrate=narrate,
            )
            summary = res["summary"]
            if res.get("cached"):
                st.caption("Loaded from cache")

            st.subheader("Overview")
            st.write(summary["overview"])

            st.subheader("Key Points")
            for kp in summary["key_points"]:
                st.markdown(f"- {kp}")

            st.subheader("Page References")
            for ref in summary["page_references"]:
                st.markdown(f"- {ref}")

            if res.get("audio_url"):
                st.subheader("🎧 Audio Narration")
                audio_bytes = fetch_audio(res["audio_url"])
                st.audio(audio_bytes, format="audio/mp3")
        except Exception as exc:
            st.error(f"Summarization failed: {exc}")
