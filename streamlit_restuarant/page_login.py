import streamlit as st
import requests
from utils_auth import set_session, logout, current_user
from page_header import inject_base_css, render_hero

def render_login():
    st.set_page_config(page_title="Login — WhatsApp Eats")

    inject_base_css()
    API = st.secrets.get("API_BASE", "http://localhost:8000")

    # ---- Quick theme polish (pure CSS, no external assets)
    st.markdown("""
        <style>
        .stApp {
            background: radial-gradient(1200px 600px at 10% 0%, #f7fafc 0%, #eef2ff 35%, #f8fafc 70%);
        }
        .main .block-container { max-width: 720px; padding-top: 2.5rem; }
        .card {
            background: rgba(255,255,255,0.75);
            backdrop-filter: blur(8px);
            border: 1px solid rgba(0,0,0,0.06);
            border-radius: 18px; padding: 26px 26px 18px 26px;
            box-shadow: 0 8px 24px rgba(0,0,0,0.06);
        }
        .brand { font-weight: 700; letter-spacing: .2px; font-size: 1.6rem; margin: 0; }
        .kicker {
            color: #6366f1; font-weight: 700; font-size: .82rem; text-transform: uppercase;
            letter-spacing: .14em; margin-bottom: .25rem;
        }
        .sub { color: #475569; margin-top: .35rem; margin-bottom: 0; }
        .hint { color: #6b7280; font-size: .9rem; }
        .footer { color: #6b7280; font-size: .78rem; text-align: center; margin-top: 14px; }
        </style>
    """, unsafe_allow_html=True)

    # ---- Header / hero
    col_logo, col_title = st.columns([1, 6], vertical_alignment="center")
    with col_logo:
        st.markdown("### 🟣")
    with col_title:
        st.markdown('<div class="kicker">WhatsApp Eats</div>', unsafe_allow_html=True)
        st.markdown('<div class="brand">Welcome back</div>', unsafe_allow_html=True)
        st.markdown('<p class="sub">Sign in to manage menus, track orders, and run the kitchen.</p>', unsafe_allow_html=True)

    st.write("")  # spacer

    # ---- Already logged in
    u = current_user()
    if u:
        with st.container():
            st.success(f"Logged in as **{u['email']}** ({u['role']}) — Restaurant **#{u['restaurant_id']}**")
            cols = st.columns([1, 1])
            with cols[0]:
                if st.button("🔄 Log out"):
                    logout()
            with cols[1]:
                st.button("📦 Go to Orders", use_container_width=True)
        return

    # ---- Login card (username + password + restaurant)
    with st.container():
        st.markdown('<div class="card">', unsafe_allow_html=True)

        with st.form("login_form", clear_on_submit=False):
            username = st.text_input("Username", placeholder="e.g. owner")
            password = st.text_input("Password", type="password", placeholder="Your password")
            restaurant_id = st.number_input("Restaurant ID", value=1, min_value=1, step=1)
            submit = st.form_submit_button("Continue →", use_container_width=True)

        if submit:
            if not username or not password:
                st.error("Please enter your username and password.")
            else:
                try:
                    r = requests.post(
                        f"{API}/v1/admin/login",
                        json={"username": username, "password": password, "restaurant_id": int(restaurant_id)},
                        timeout=10
                    )
                    if not r.ok:
                        # Try to show API's error key if present
                        try:
                            msg = r.json().get("error", "login_failed")
                        except Exception:
                            msg = f"login_failed ({r.status_code})"
                        st.error(msg)
                    else:
                        data = r.json()
                        # Persist user + tokens in session (utils_auth handles structure)
                        set_session(
                            user=data["user"],
                            access_token=data["access_token"],
                            refresh_token=data["refresh_token"],
                        )
                        st.success("Logged in. Redirecting…")
                        st.rerun()
                except Exception as e:
                    st.error(f"Login failed: {e}")

        st.markdown('</div>', unsafe_allow_html=True)

    st.markdown('<div class="footer">By signing in you agree to our Terms and Privacy Policy.</div>', unsafe_allow_html=True)
