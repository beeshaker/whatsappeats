import streamlit as st

def inject_base_css():
    """Inject shared gradient + card CSS across all pages."""
    st.markdown("""
        <style>
        .stApp {
            background: radial-gradient(1200px 600px at 10% 0%, #f7fafc 0%, #eef2ff 35%, #f8fafc 70%);
        }
        .main .block-container { max-width: 960px; padding-top: 2.5rem; }
        .card {
            background: rgba(255,255,255,0.75);
            backdrop-filter: blur(8px);
            border: 1px solid rgba(0,0,0,0.06);
            border-radius: 18px; padding: 26px;
            box-shadow: 0 8px 24px rgba(0,0,0,0.06);
            margin-bottom: 1rem;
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

def render_hero(title: str, subtitle: str, emoji: str = "🟣", kicker: str = "WhatsApp Eats"):
    """Reusable hero header with logo/emoji, kicker, title and subtitle."""
    col_logo, col_title = st.columns([1, 6], vertical_alignment="center")
    with col_logo:
        st.markdown(f"### {emoji}")
    with col_title:
        st.markdown(f'<div class="kicker">{kicker}</div>', unsafe_allow_html=True)
        st.markdown(f'<div class="brand">{title}</div>', unsafe_allow_html=True)
        st.markdown(f'<p class="sub">{subtitle}</p>', unsafe_allow_html=True)
    st.write("")  # spacer
