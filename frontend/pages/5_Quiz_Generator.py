import streamlit as st
from api_client import list_documents, generate_quiz, submit_quiz

st.set_page_config(page_title="Quiz Generator — LearnLens", page_icon="🧠", layout="wide")
st.title("🧠 Quiz Generator")

tenant_id = st.sidebar.selectbox("Active Tenant", ["demo-tenant-a", "demo-tenant-b"])

ready_docs = {}
try:
    for d in list_documents(tenant_id=tenant_id):
        if d["status"] == "ready":
            ready_docs[f"{d['filename']} ({d['page_count']}p)"] = d
except Exception as exc:
    st.warning(f"Could not load documents: {exc}")

if not ready_docs:
    st.info("Upload and index at least one PDF first.")
    st.stop()

col1, col2, col3, col4 = st.columns(4)
with col1:
    doc_label = st.selectbox("Select document", list(ready_docs.keys()))
    doc_obj = ready_docs[doc_label]
with col2:
    num_q = st.number_input("Questions", min_value=1, max_value=15, value=5)
with col3:
    difficulty = st.selectbox("Difficulty", ["easy", "medium", "hard"], index=1)
with col4:
    language = st.selectbox("Language", ["en", "ar"], format_func=lambda x: "English" if x == "en" else "Arabic")

c1, c2 = st.columns(2)
with c1:
    page_start = st.number_input("From page", min_value=1, max_value=max(1, doc_obj["page_count"]), value=1)
with c2:
    page_end = st.number_input("To page", min_value=1, max_value=max(1, doc_obj["page_count"]), value=max(1, doc_obj["page_count"]))

if st.button("Generate Quiz", type="primary"):
    with st.spinner("Generating validated multiple-choice questions..."):
        try:
            quiz = generate_quiz(
                doc_id=doc_obj["id"],
                tenant_id=tenant_id,
                num_questions=int(num_q),
                difficulty=difficulty,
                language=language,
                page_start=int(page_start),
                page_end=int(page_end),
            )
            st.session_state["active_quiz"] = quiz
            st.session_state["quiz_result"] = None
        except Exception as exc:
            st.error(f"Quiz generation failed: {exc}")

quiz = st.session_state.get("active_quiz")
if quiz:
    st.divider()
    with st.form("quiz_form"):
        selected_answers = {}
        for idx, q in enumerate(quiz["questions"]):
            st.markdown(f"**Q{idx + 1}. {q['question']}**")
            selected_answers[idx] = st.radio(
                label=f"Select answer for Q{idx + 1}",
                options=q["options"],
                key=f"quiz_{quiz['quiz_id']}_{idx}",
                label_visibility="collapsed",
            )
        submitted = st.form_submit_button("Submit Quiz", type="primary")

    if submitted:
        try:
            result = submit_quiz(
                quiz_id=quiz["quiz_id"],
                answers=selected_answers,
                tenant_id=tenant_id,
            )
            st.session_state["quiz_result"] = result
        except Exception as exc:
            st.error(f"Grading failed: {exc}")

result = st.session_state.get("quiz_result")
if result:
    st.success(
        f"Score: **{result['score_percent']}%** "
        f"({result['correct_count']} / {result['total_questions']} correct)"
    )
    for fb in result["feedback"]:
        icon = "✅" if fb["is_correct"] else "❌"
        with st.container(border=True):
            st.markdown(f"{icon} **Q{fb['question_index'] + 1}: {fb['question']}**")
            st.write(f"Your answer: `{fb['selected']}` | Correct answer: `{fb['correct_answer']}` | Source: **Page {fb['source_page']}**")
            st.caption(fb["explanation"])
