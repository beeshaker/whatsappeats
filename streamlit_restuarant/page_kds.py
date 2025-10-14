import os, time
import streamlit as st
from page_header import inject_base_css, render_hero
from utils_auth import require_role, authed_get, authed_post

# Optional quick JWT debug
if st.button("🔍 Debug JWT"):
    r = authed_get("/debug/jwt")
    st.write("ME:", r.status_code, r.text)
    try: st.json(r.json())
    except Exception: st.write(r.text)
    _ = authed_get("/v1/admin/me")

class KDSPage:
    """
    Kitchen Display System
    - Uses API-enum-safe status mapping
    - Checkbox-driven auto-refresh (sleep + rerun)
    """

    # Map UI labels -> API enum values (adjust to match your backend exactly)
    STATUS_MAP = {
        "Payment pending": "payment_pending",  # <-- backend enum (replaces 'pending')
        "Paid": "paid",
        "Accepted": "accepted",
        "Preparing": "preparing",
        "Ready for pickup": "ready_for_pickup",
        "Completed": "completed",
        "Cancelled": "cancelled",
        "Rejected": "rejected",
        # Add more if your API supports them
        # "Cart": "cart",
    }

    DEFAULT_LABELS = [
        "Payment pending", "Paid", "Accepted", "Preparing", "Ready for pickup"
    ]

    def __init__(self):
        self.poll_seconds = int(os.getenv("KDS_POLL_SECONDS", "15"))
        self.auto_refresh = st.session_state.get("kds_auto_refresh", False)
        self.poll_seconds = st.session_state.get("kds_poll_seconds", self.poll_seconds)

    def render(self):
        inject_base_css()
        render_hero("Kitchen Display (KDS)", "Accept orders and mark them ready.", "📺")

        u = require_role("owner", "manager", "kitchen")
        st.caption(f"Logged in as {u['email']} ({u['role']})")

        params = self._render_filters()

        with st.spinner("Loading orders..."):
            r = authed_get("/v1/admin/orders", params=params)

        if not r.ok:
            self._render_error(r, params)
            return

        orders = r.json() or []
        if not orders:
            st.info("No orders match the current filters.")
            self._maybe_refresh()
            return

        self._render_orders(orders)
        st.caption("Tip: toggle auto-refresh above to keep this view live.")
        self._maybe_refresh()

    # ---------- UI ----------

    def _render_filters(self) -> dict:
        params = {}
        with st.container():
            c1, c2, c3 = st.columns([3, 1.2, 1.2])

            with c1:
                chosen_labels = st.multiselect(
                    "Statuses to show",
                    options=list(self.STATUS_MAP.keys()),
                    default=self.DEFAULT_LABELS,
                    help="Clear all or check 'All' to show every status."
                )

            with c2:
                st.write("")  # spacer
                all_on = st.checkbox("All statuses", value=(len(chosen_labels) == 0))
                if all_on:
                    chosen_labels = []  # send none -> show all

            with c3:
                self.auto_refresh = st.checkbox("Auto-refresh", value=self.auto_refresh)
                st.session_state["kds_auto_refresh"] = self.auto_refresh

        # Poll interval selector (only when auto enabled)
        if self.auto_refresh:
            self.poll_seconds = st.number_input(
                "Refresh every (seconds)", min_value=3, max_value=120,
                value=int(self.poll_seconds), step=1, help="How often to refresh"
            )
            st.session_state["kds_poll_seconds"] = int(self.poll_seconds)

        # Convert labels -> API enums
        chosen_api = [self.STATUS_MAP[lbl] for lbl in chosen_labels]
        if chosen_api:
            params["status"] = ",".join(chosen_api)

        st.caption("Showing: " + (", ".join(chosen_labels) if chosen_labels else "ALL"))
        return params

    def _render_error(self, response, sent_params):
        try:
            err = response.json().get("error", response.text)
        except Exception:
            err = response.text
        st.error(f"Could not load orders: {err}")
        with st.expander("Details"):
            st.write("HTTP", response.status_code)
            st.write("Sent params", sent_params)
            st.write("Note: Authorization and X-Tenant-Id set by utils_auth.")

    def _render_orders(self, orders):
        for o in orders:
            with st.container(border=True):
                st.markdown(
                    f"**Order #{o.get('id','?')}** — {o.get('status','?')} — **KSh {o.get('amount_total','?')}**"
                )
                items = o.get("items", []) or []
                if items:
                    for it in items:
                        line = f"- {it.get('qty','?')}× {it.get('name','?')}"
                        if it.get("variant"):
                            line += f" ({it['variant']})"
                        st.write(line)
                else:
                    st.caption("No item lines available.")

                c1, c2, c3, c4 = st.columns([1, 1, 1, 2])
                with c1:
                    self._btn_accept(o)
                with c2:
                    self._btn_mark_ready(o)
                with c3:
                    self._btn_mark_completed(o)
                with c4:
                    st.caption(f"Created: {o.get('created_at') or '—'}")

    # ---------- Actions ----------

    def _btn_accept(self, o):
        if o.get("status") == "paid":
            if st.button("Accept", key=f"a{o['id']}"):
                rr = authed_post("/v1/kitchen/accept", json={"order_id": o["id"]})
                self._handle_action_response(rr)

    def _btn_mark_ready(self, o):
        if o.get("status") in ("accepted", "preparing"):
            if st.button("Mark Ready", key=f"r{o['id']}"):
                rr = authed_post("/v1/kitchen/ready", json={"order_id": o["id"]})
                self._handle_action_response(rr)

    def _btn_mark_completed(self, o):
        if o.get("status") == "ready_for_pickup":
            if st.button("Complete", key=f"c{o['id']}"):
                rr = authed_post("/v1/kitchen/complete", json={"order_id": o["id"]})
                self._handle_action_response(rr)

    def _handle_action_response(self, rr):
        if not rr.ok:
            try: st.error(rr.json().get("error", rr.text))
            except Exception: st.error(rr.text)
        st.rerun()

    # ---------- Auto-refresh ----------

    def _maybe_refresh(self):
        if self.auto_refresh and self.poll_seconds > 0:
            # Sleep then rerun – simple, native, no extra packages
            time.sleep(int(self.poll_seconds))
            st.rerun()

def render_kds():
    KDSPage().render()
