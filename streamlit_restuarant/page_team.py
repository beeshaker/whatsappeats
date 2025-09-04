import streamlit as st
from utils_auth import require_role, current_user

def render_team():
    st.title("👥 Team")
    u = require_role("owner", "manager")
    st.info("Invites/roles coming soon. Your current session user:")
    st.code(current_user(), language="json")
