import streamlit as st

from api_client import login
_USER_STATE_KEYS = ("chat_history", "active_quiz", "quiz_result", "confirm_delete")

def _clear_user_state():
    for k in _USER_STATE_KEYS:
        st.session_state.pop(k, None)

def require_login(admin_only: bool = False) -> str:
    """Show the login form until signed in. Returns the user's tenant_id.
    Call at the top of every page, right after st.set_page_config."""
    if not st.session_state.get("token"):
        st.title("🔐 Sign in to LearnLens")
        with st.form("login_form"):
            email = st.text_input("Email")
            password = st.text_input("Password", type="password")
            submitted = st.form_submit_button("Sign in", type="primary")
        if submitted:
            try:
                data = login(email, password)
                _clear_user_state() 
                st.session_state["token"] = data["access_token"]
                st.session_state["user"] = data["user"]
                st.rerun()
            except Exception as exc:
                st.error(str(exc))
        st.stop()

    user = st.session_state["user"]
    with st.sidebar:
        st.caption(f"**{user['email']}**  \nTenant: `{user['tenant_id']}` · Role: `{user['role']}`")
        if st.button("Sign out"):
            _clear_user_state()
            for k in ("token", "user"):
                st.session_state.pop(k, None)
            st.rerun()

    if admin_only and user["role"] != "admin":
        st.error("This page requires the admin role.")
        st.stop()
    return user["tenant_id"]

