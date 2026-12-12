import streamlit as st
from api_client import list_documents, chat_with_ai
from auth_ui import require_login

st.set_page_config(page_title="Text with AI — LearnLens", page_icon="💬", layout="wide")
st.title("💬 Text with AI (Grounded Bilingual Chat)")

tenant_id = require_login()

doc_options = {"All documents": None}
try:
    for d in list_documents(tenant_id=tenant_id):
        if d["status"] == "ready":
            doc_options[f"{d['filename']} ({d['page_count']}p)"] = d["id"]
except Exception:
    pass

selected_doc = st.sidebar.selectbox("Filter by document", list(doc_options.keys()))
if st.sidebar.button("Clear chat"):
    st.session_state["chat_history"] = []

if "chat_history" not in st.session_state:
    try:
        st.session_state["chat_history"] = chat_history()
    except Exception:
        st.session_state["chat_history"] = []

for msg in st.session_state["chat_history"]:
    with st.chat_message(msg["role"]):
        st.markdown(msg["content"])
        if msg.get("citations"):
            with st.expander("Sources"):
                for c in msg["citations"]:
                    st.markdown(f"**{c['filename']} · Page {c['page']}** — {c['snippet'][:250]}...")

prompt = st.chat_input("Ask a question in English or Arabic...")
if prompt:
    st.session_state["chat_history"].append({"role": "user", "content": prompt})
    with st.chat_message("user"):
        st.markdown(prompt)

    with st.chat_message("assistant"):
        with st.spinner("Retrieving passages & generating grounded answer..."):
            try:
                api_history = [
                    {"role": m["role"], "content": m["content"]}
                    for m in st.session_state["chat_history"][:-1]
                ]
                res = chat_with_ai(
                    query=prompt,
                    tenant_id=tenant_id,
                    doc_id=doc_options[selected_doc],
                    history=api_history,
                )
                answer = res["answer"]
                citations = res.get("citations", [])
                st.markdown(answer)
                if citations:
                    with st.expander("Sources"):
                        for c in citations:
                            st.markdown(
                                f"**{c['filename']} · Page {c['page']}** "
                                f"*(score: `{c['score']:.4f}`)*\n\n{c['snippet'][:300]}..."
                            )
                st.session_state["chat_history"].append(
                    {"role": "assistant", "content": answer, "citations": citations}
                )
            except Exception as exc:
                st.error(f"Chat failed: {exc}")
