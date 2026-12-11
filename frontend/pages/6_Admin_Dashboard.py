import pandas as pd
import streamlit as st
from api_client import (
    admin_audit,
    admin_evaluations,
    admin_overview,
    admin_reviews,
    rate_review,
    create_user,
    list_users,
    rate_review,
)
from auth_ui import require_login

st.set_page_config(page_title="Admin Dashboard — LearnLens", page_icon="🛡️", layout="wide")
st.title("🛡️ Admin Dashboard")

tenant_id = require_login(admin_only=True)

# Targets from the proposal (Section 5.2)
TARGETS = {
    "faithfulness": 0.80,
    "answer_relevancy": 0.80,
    "context_precision": 0.70,
    "context_recall": 0.75,
}

tab_overview, tab_review, tab_eval, tab_security, tab_users = st.tabs(
     ["📊 Overview", "📝 Review Queue", "🧪 Evaluation (RAGAS)", "🔒 Security Log", "👥 Users"]
)

# ---------------- Overview ----------------
with tab_overview:
    try:
        ov = admin_overview(tenant_id)
        c1, c2, c3, c4, c5 = st.columns(5)
        c1.metric("Documents", ov["documents"])
        c2.metric("Quizzes taken", ov["quizzes"], help="Quizzes generated for this tenant")
        c3.metric("Avg quiz score", f"{ov['avg_quiz_score']}%" if ov["avg_quiz_score"] is not None else "—")
        c4.metric("Avg human rating", f"{ov['avg_rating']} / 5" if ov["avg_rating"] is not None else "—")
        c5.metric("Security events", ov["security_events"])

        left, right = st.columns(2)
        with left:
            st.subheader("Documents by status")
            if ov["docs_by_status"]:
                st.bar_chart(pd.Series(ov["docs_by_status"]))
            else:
                st.info("No documents yet.")
        with right:
            st.subheader("Human rating distribution")
            dist = pd.Series({str(k): v for k, v in ov["rating_distribution"].items()})
            if dist.sum() > 0:
                st.bar_chart(dist)
            else:
                st.info("No rated answers yet.")
        st.caption(f"{ov['rated_answers']} of {ov['chat_traces']} chat answers rated by a human.")
    except Exception as exc:
        st.error(f"Could not load overview: {exc}")

# ---------------- Review queue ----------------
with tab_review:
    unrated_only = st.checkbox("Show only unrated answers", value=True)
    try:
        reviews = admin_reviews(tenant_id, unrated_only=unrated_only)
        if not reviews:
            st.info("No answers to review. Ask something in **Text with AI** first.")
        for r in reviews:
            label = f"{'⭐ ' + str(r['rating']) if r['rating'] else '🆕'} · {r['query'][:80]}"
            with st.expander(label):
                st.markdown(f"**Question:** {r['query']}")
                st.markdown(f"**Answer:**\n\n{r['answer']}")
                if r.get("contexts"):
                    with st.expander("Retrieved contexts"):
                        for c in r["contexts"]:
                            st.markdown(f"**{c['filename']} · p.{c['page']}**")
                            st.caption(c["text"][:300] + "...")
                rating = st.slider("Rating", 1, 5, r["rating"] or 3, key=f"rate_{r['id']}")
                comment = st.text_input("Comment", r.get("comment") or "", key=f"cmt_{r['id']}")
                if st.button("Save review", key=f"save_{r['id']}", type="primary"):
                    try:
                        rate_review(r["id"], rating, comment, tenant_id=tenant_id)
                        st.success("Saved.")
                        st.rerun()
                    except Exception as exc:
                        st.error(f"Could not save: {exc}")
    except Exception as exc:
        st.error(f"Could not load reviews: {exc}")

# ---------------- Evaluation ----------------
with tab_eval:
    try:
        runs = admin_evaluations()
        if not runs:
            st.info("No evaluation runs yet. Run `python eval/run_ragas.py` to create one.")
        else:
            latest = runs[0]["metrics_json"]
            st.subheader("Latest RAGAS run vs. targets")
            rows = []
            for name, target in TARGETS.items():
                val = latest.get(name)
                rows.append(
                    {
                        "Metric": name,
                        "Score": round(val, 3) if isinstance(val, (int, float)) else None,
                        "Target": target,
                        "Status": "✅" if isinstance(val, (int, float)) and val >= target else "❌",
                    }
                )
            st.dataframe(pd.DataFrame(rows), width="stretch", hide_index=True)

            # Human vs automated comparison
            try:
                ov = admin_overview(tenant_id)
                faith = latest.get("faithfulness")
                if ov["avg_rating"] is not None and isinstance(faith, (int, float)):
                    st.subheader("Human vs. RAGAS")
                    st.bar_chart(
                        pd.Series(
                            {
                                "Human rating (normalised 0–1)": ov["avg_rating"] / 5,
                                "RAGAS faithfulness": faith,
                            }
                        )
                    )
            except Exception:
                pass

            if len(runs) > 1:
                st.subheader("History")
                hist = pd.DataFrame(
                    [
                        {"run": r["created_at"][:16], **{k: r["metrics_json"].get(k) for k in TARGETS}}
                        for r in reversed(runs)
                    ]
                ).set_index("run")
                st.line_chart(hist)

            with st.expander("Raw metrics (latest run)"):
                st.json(latest)
    except Exception as exc:
        st.error(f"Could not load evaluations: {exc}")

# ---------------- Security log ----------------
with tab_security:
    try:
        events = admin_audit(tenant_id)
        if not events:
            st.info("No security events logged for this tenant.")
        else:
            df = pd.DataFrame(events)
            types = ["All"] + sorted(df["event_type"].unique().tolist())
            chosen = st.selectbox("Event type", types)
            if chosen != "All":
                df = df[df["event_type"] == chosen]
            st.dataframe(df, width="stretch", hide_index=True)
    except Exception as exc:
        st.error(f"Could not load security log: {exc}")

        # ---------------- Users ----------------
with tab_users:
    st.subheader("Add a user to your tenant")
    with st.form("create_user_form", clear_on_submit=True):
        new_email = st.text_input("Email")
        new_password = st.text_input("Password (min 8 characters)", type="password")
        new_role = st.selectbox("Role", ["member", "admin"])
        create = st.form_submit_button("Create user", type="primary")
    if create:
        if not new_email.strip() or len(new_password) < 8:
            st.error("Enter an email and a password of at least 8 characters.")
        else:
            try:
                u = create_user(new_email, new_password, new_role)
                st.success(f"Created {u['email']} ({u['role']}).")
            except Exception as exc:
                st.error(f"Could not create user: {exc}")

    st.subheader("Users in this tenant")
    try:
        st.dataframe(pd.DataFrame(list_users())[["email", "role", "id"]],
                     width="stretch", hide_index=True)
    except Exception as exc:
        st.error(f"Could not load users: {exc}")