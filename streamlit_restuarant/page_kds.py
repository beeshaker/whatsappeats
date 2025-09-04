import streamlit as st
from page_header import inject_base_css, render_hero
from utils_auth import require_role, authed_get, authed_post
from utils_auth import authed_get
import streamlit as st

if st.button("🔍 Debug JWT"):
    r = authed_get("/debug/jwt")
    st.write("ME:", r.status_code, r.text)
    print("ME:", r.status_code, r.text)
    try: st.json(r.json())
    except: st.write(r.text)
    r = authed_get("/v1/admin/me")
    


def render_kds():
    inject_base_css()
    render_hero("Kitchen Display (KDS)", "Accept orders and mark them ready.", "📺")

    # Require an authenticated session with proper role
    u = require_role("owner", "manager", "kitchen")
    
    st.caption(f"Logged in as {u['email']} ({u['role']})")

    statuses = ["paid", "accepted", "preparing", "ready_for_pickup"]
    status_csv = ",".join(statuses)

    # Optional quick filters on top
    st.caption("Showing statuses: " + ", ".join(statuses))

    # Fetch orders (no caching to prevent caching 401/403 responses)
    with st.spinner("Loading orders..."):
        r = authed_get("/v1/admin/orders", params={"status": status_csv})

    if not r.ok:
        # Try to surface API error JSON; otherwise show raw text
        try:
            err = r.json().get("error", r.text)
        except Exception:
            err = r.text
        st.error(f"Could not load orders: {err}")
        # Helpful debug (toggleable)
        with st.expander("Details"):
            st.write("HTTP", r.status_code)
            st.write("Headers sent include Authorization and X-Tenant-Id from utils_auth.")
        return

    orders = r.json() or []

    if not orders:
        st.info("No orders yet. Create one via API or the customer flow.")
        return

    # Render order cards
    for o in orders:
        with st.container(border=True):
            st.markdown(f"**Order #{o['id']}** — {o['status']} — **KSh {o['amount_total']}**")
            items = o.get("items", [])
            if items:
                for it in items:
                    line = f"- {it.get('qty','?')}× {it.get('name','?')}"
                    if it.get("variant"):
                        line += f" ({it['variant']})"
                    st.write(line)
            else:
                st.caption("No item lines available.")

            c1, c2, c3 = st.columns([1, 1, 2])
            with c1:
                if o["status"] == "paid":
                    if st.button("Accept", key=f"a{o['id']}"):
                        rr = authed_post("/v1/kitchen/accept", json={"order_id": o["id"]})
                        if not rr.ok:
                            try:
                                st.error(rr.json().get("error", rr.text))
                            except Exception:
                                st.error(rr.text)
                        st.rerun()
            with c2:
                if o["status"] in ("accepted", "preparing"):
                    if st.button("Mark Ready", key=f"r{o['id']}"):
                        rr = authed_post("/v1/kitchen/ready", json={"order_id": o["id"]})
                        if not rr.ok:
                            try:
                                st.error(rr.json().get("error", rr.text))
                            except Exception:
                                st.error(rr.text)
                        st.rerun()
            with c3:
                st.caption(f"Created: {o.get('created_at') or '—'}")

    st.caption("Tip: this view auto-updates when you click actions. Use the browser refresh to poll for new orders.")
