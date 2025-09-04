import streamlit as st
import requests
from utils_auth import require_role

def render_menu():
    API = st.secrets.get("API_BASE", "http://localhost:8000")
    st.title("🧾 Menu Manager")

    u = require_role("owner", "manager")

    restaurant_id = st.number_input("Restaurant ID", value=u["restaurant_id"], min_value=1)

    with st.spinner("Loading catalog..."):
        r = requests.get(
            f"{API}/v1/catalog",
            params={"restaurant_id": restaurant_id},
            headers={"X-Tenant-Id": str(u["tenant_id"])}
        )

    if not r.ok:
        st.error(r.text)
        return

    cat = r.json()
    sections_by_id = {s["id"]: s["name"] for s in cat["sections"]}

    st.subheader("Items")
    for it in cat["items"]:
        with st.container(border=True):
            left, right = st.columns([3, 1])
            with left:
                st.markdown(f"**{it['name']}** — KSh {it['price']}")
                if it.get("desc"):
                    st.caption(it["desc"])
                sec = sections_by_id.get(it.get("section_id")) or "—"
                st.caption(f"Section: {sec}")
                vs = [v["name"] for v in cat["variants"] if v["item_id"] == it["id"]]
                st.caption("Variants: " + (", ".join(vs) if vs else "—"))
            with right:
                st.metric("Available", "Yes" if it["available"] else "No")
                st.button("Toggle (coming soon)", disabled=True, key=f"tgl{it['id']}")
