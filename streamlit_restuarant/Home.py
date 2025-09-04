# streamlit_restaurant/Home.py
import streamlit as st
from utils_auth import current_user
import page_login, page_menu, page_kds, page_orders, page_team

st.set_page_config(page_title="Restaurant Admin — WhatsApp Eats", layout="wide")

u = current_user()

# Build navigation with UNIQUE url_pathname for each page
nav = st.navigation(
    {
        "Admin": [
            st.Page(page_login.render_login,   title="🔐 Login / Logout")
        ]
    },
    position="sidebar",
    expanded=True,
)


# Sidebar context (current user)
with st.sidebar:
    
    
    if u:
        # Build navigation with UNIQUE url_pathname for each page
        nav = st.navigation(            
                [
                    st.Page(page_login.render_login,   title="🔐 Login / Logout"),
                    st.Page(page_menu.render_menu,     title="🧾 Menu Manager"),
                    st.Page(page_kds.render_kds,       title="👨🏽‍🍳 Kitchen Display"),
                    st.Page(page_orders.render_orders, title="📦 Orders Admin"),   # changed icon
                    st.Page(page_team.render_team,     title="👥 Team"),
                ]
            ,
            position="sidebar",
            expanded=True,
        )

        st.success(f"{u['email']} • {u['role']}")
        st.caption(f"Restaurant #{u['restaurant_id']} • Tenant #{u['tenant_id']}")
    else:
        st.info("Not logged in")

# Render the selected page
nav.run()
