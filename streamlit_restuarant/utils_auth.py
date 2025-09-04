import time
import requests
import streamlit as st
from typing import Iterable, Optional

# ---------- Session setters / getters ----------
def set_session(user: dict, access_token: str = "", refresh_token: str = ""):
    """Store user session data."""
    st.session_state["user"] = user
    st.session_state["access_token"] = access_token
    st.session_state["refresh_token"] = refresh_token
    st.session_state["access_ts"] = int(time.time())

def current_user() -> Optional[dict]:
    """Get the current user from session state."""
    return st.session_state.get("user")

def is_logged_in() -> bool:
    """Check if the user is logged in."""
    return bool(current_user() and st.session_state.get("access_token"))

# ---------- Logout ----------
def logout():
    """Log out the user and revoke the refresh token."""
    api = st.secrets.get("API_BASE", "http://localhost:8000")
    rt = st.session_state.get("refresh_token")
    if rt:
        try:
            r = requests.post(f"{api}/v1/admin/logout", json={"refresh_token": rt}, timeout=4)
            if not r.ok:
                st.warning(f"Logout warning: {r.json().get('error', r.text)}")
        except Exception as e:
            st.warning(f"Logout failed: {str(e)}")
    for k in ("user", "access_token", "refresh_token", "access_ts"):
        st.session_state.pop(k, None)
    st.session_state["redirect_to_login"] = True
    st.rerun()

# ---------- Internal: auth headers w/ auto-refresh ----------
def _get_headers():
    """Generate headers for authenticated requests with auto-refresh."""
    api = st.secrets.get("API_BASE", "http://localhost:8000")
    at = st.session_state.get("access_token")
    rt = st.session_state.get("refresh_token")
    user = current_user()

    if not user or not at:
        st.error("Please log in to continue.")
        st.session_state["redirect_to_login"] = True
        st.rerun()
        return {"Content-Type": "application/json"}

    # Refresh token if older than 15 minutes (ACCESS_TTL_MIN ≈ 20)
    try:
        age = int(time.time()) - int(st.session_state.get("access_ts", 0))
        if age > 60 * 15 and rt:
            r = requests.post(f"{api}/v1/admin/refresh", json={"refresh_token": rt}, timeout=6)
            if r.ok:
                st.session_state["access_token"] = r.json()["access_token"]
                st.session_state["access_ts"] = int(time.time())
            else:
                st.error(f"Token refresh failed: {r.json().get('error', r.text)}")
                logout()
                return {"Content-Type": "application/json"}
    except Exception as e:
        st.error(f"Error refreshing token: {str(e)}")
        logout()
        return {"Content-Type": "application/json"}

    return {
        "Content-Type": "application/json",
        "Authorization": f"Bearer {st.session_state['access_token']}",
        "X-Tenant-Id": str(user.get("tenant_id")),
    }

# ---------- Convenience HTTP wrappers ----------
def authed_get(path: str, params=None):
    """Make an authenticated GET request with token refresh."""
    api = st.secrets.get("API_BASE", "http://localhost:8000")
    headers = _get_headers()
    if "Authorization" not in headers:
        return requests.get(f"{api}{path}", headers=headers, params=params or {})
    r = requests.get(f"{api}{path}", headers=headers, params=params or {})
    if r.status_code == 401:
        # Try refreshing token and retry
        headers = _get_headers()
        if "Authorization" in headers:
            r = requests.get(f"{api}{path}", headers=headers, params=params or {})
    return r

def authed_post(path: str, json=None):
    """Make an authenticated POST request with token refresh."""
    api = st.secrets.get("API_BASE", "http://localhost:8000")
    headers = _get_headers()
    if "Authorization" not in headers:
        return requests.post(f"{api}{path}", headers=headers, json=json or {})
    r = requests.post(f"{api}{path}", headers=headers, json=json or {})
    if r.status_code == 401:
        # Try refreshing token and retry
        headers = _get_headers()
        if "Authorization" in headers:
            r = requests.post(f"{api}{path}", headers=headers, json=json or {})
    return r

# ---------- Guards for pages ----------
def require_login():
    """Stop the page if not logged in."""
    if not is_logged_in():
        st.warning("Please log in to continue.")
        st.session_state["redirect_to_login"] = True
        st.rerun()
    return current_user()

def require_role(*roles: Iterable[str]):
    """
    Stop the page if not logged in or role not allowed.
    Usage: u = require_role('owner', 'manager')
    """
    u = require_login()
    if roles and u.get("role") not in roles:
        st.error("You don’t have access to this page.")
        st.session_state["redirect_to_login"] = True
        st.rerun()
    return u