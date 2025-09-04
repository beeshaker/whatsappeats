# streamlit_restaurant/page_orders.py
import streamlit as st
from utils_auth import require_role, authed_get
from page_header import inject_base_css, render_hero

def render_orders():
    inject_base_css()
    render_hero("Orders Admin", "Browse and track all customer orders.", "🧾")

    # Require user with proper roles
    u = require_role("owner", "manager", "support")

    choices = [
        "payment_pending", "paid", "accepted", "preparing",
        "ready_for_pickup", "out_for_delivery", "delivered",
        "cancelled", "rejected"
    ]
    default = ["paid", "accepted", "preparing", "ready_for_pickup"]

    status = st.multiselect("Filter by status", options=choices, default=default)

    with st.spinner("Loading orders..."):
        r = authed_get("/v1/admin/orders", params={"status": ",".join(status)})

    if not r.ok:
        try:
            err = r.json().get("error", r.text)
        except Exception:
            err = r.text
        st.error(f"Could not load orders: {err}")
        with st.expander("Details"):
            st.write("HTTP", r.status_code)
            st.write(r.text)
        return

    orders = r.json() or []
    if not orders:
        st.info("No orders yet.")
        return

    for o in orders:
        with st.container(border=True):
            st.markdown(f"**Order #{o['id']}** — {o['status']} — **KSh {o['amount_total']}**")
            st.caption(f"Created: {o.get('created_at') or '—'}")

            items = o.get("items", [])
            if items:
                for it in items:
                    line = f"- {it.get('qty','?')}× {it.get('name','?')}"
                    if it.get("variant"):
                        line += f" ({it['variant']})"
                    st.write(line)
            else:
                st.caption("No item lines available.")
