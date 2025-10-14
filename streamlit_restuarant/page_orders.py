# streamlit_restaurant/page_orders.py
import streamlit as st
from utils_auth import require_role, authed_get
from page_header import inject_base_css, render_hero

# -------------------- Status Config --------------------
# Canonical API enums you want to use from the UI perspective
STATUS_CHOICES = [
    "payment_pending", "paid", "accepted", "preparing",
    "ready_for_pickup", "out_for_delivery", "delivered",
    "cancelled", "rejected"
]

# Map any legacy/raw values -> canonical
STATUS_ALIASES = {
    "pending": "payment_pending",
    "payment_pending": "payment_pending",
}

DEFAULT_STATUSES = ["payment_pending", "paid", "accepted", "ready_for_pickup"]

BADGE_STYLES = {
    "payment_pending": ("#fff3e0", "#e65100", "💰", "Payment pending"),
    "paid": ("#e0f7fa", "#006064", "💸", "Paid"),
    "accepted": ("#e8f5e9", "#1b5e20", "👍", "Accepted"),
    "preparing": ("#fff8e1", "#e65100", "👩‍🍳", "Preparing"),
    "ready_for_pickup": ("#ede7f6", "#4527a0", "📦", "Ready for pickup"),
    "out_for_delivery": ("#e3f2fd", "#0d47a1", "🚚", "Out for delivery"),
    "delivered": ("#f1f8e9", "#33691e", "✅", "Delivered"),
    "cancelled": ("#ffebee", "#b71c1c", "✖️", "Cancelled"),
    "rejected": ("#ffebee", "#b71c1c", "⛔", "Rejected"),
}

def canon_status(s: str) -> str:
    """Normalize any backend value to our canonical enums."""
    if not s:
        return ""
    s = s.lower().strip()
    return STATUS_ALIASES.get(s, s)

def badge(status: str) -> str:
    """Return a small HTML badge for a given (raw) order status."""
    s = canon_status(status)
    bg, fg, ico, label = BADGE_STYLES.get(s, ("#eceff1", "#263238", "•", s.replace("_", " ") or "—"))
    return f"""
    <span style="
        display:inline-block;
        padding:2px 8px;
        border-radius:999px;
        background:{bg};
        color:{fg};
        font-weight:600;
        font-size:12px;">
        {ico} {label}
    </span>
    """

# -------------------- Main Renderer --------------------
def render_orders():
    inject_base_css()
    render_hero("Orders Admin", "Browse and track all customer orders.", "🧾")

    # Require user with proper roles
    _ = require_role("owner", "manager", "support")

    # Status filter (UI uses canonical values)
    status = st.multiselect(
        "Filter by status",
        options=STATUS_CHOICES,
        default=DEFAULT_STATUSES,
        help="Select one or more order statuses to filter results."
    )

    # Build params using canonical values (server accepts payment_pending)
    params = {}
    if status:
        params["status"] = ",".join(status)

    with st.spinner("Loading orders..."):
        r = authed_get("/v1/admin/orders", params=params)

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

    # Summary line
    total_amt = sum(float(o.get("amount_total") or 0) for o in orders)
    st.caption(f"Showing **{len(orders)}** orders • Total **KSh {total_amt:,.0f}**")

    # Render orders
    for o in orders:
        s_raw = o.get("status")
        s = canon_status(s_raw)  # normalize for display
        with st.container(border=True):
            st.markdown(
                f"**Order #{o.get('id','?')}** — "
                f"{badge(s_raw)} — "
                f"**KSh {float(o.get('amount_total') or 0):,.0f}**",
                unsafe_allow_html=True
            )
            st.caption(f"Created: {o.get('created_at') or '—'}")

            items = o.get("items", [])
            if items:
                for it in items:
                    qty = it.get('qty', '?')
                    name = it.get('name', '?')
                    variant = it.get('variant')
                    line = f"- {qty}× {name}" + (f" ({variant})" if variant else "")
                    st.write(line)
            else:
                st.caption("No item lines available.")
