# app.py (drop-in)
from __future__ import annotations

import os
from datetime import datetime as dt, timedelta
from typing import List, Optional

from dotenv import load_dotenv
from flask import Flask, jsonify, request
from flask_cors import CORS
from flask_limiter import Limiter
from flask_limiter.util import get_remote_address
from sqlalchemy import select

from db import Base, engine, get_session
import models  # noqa: F401 (ensure models register before create_all)
from service import OrderService
from licensing import license_required
from auth import auth_required, make_tokens, verify_password  # hash_password unused here
from models import RestaurantUser, Restaurant, RefreshToken

# ------------------- Bootstrap -------------------
load_dotenv()

app = Flask(__name__)
CORS(app, resources={r"/*": {"origins": os.getenv("CORS_ORIGINS", "*").split(",")}})

limiter = Limiter(get_remote_address, app=app, default_limits=[])

# Create tables if missing (migrations recommended for prod)
Base.metadata.create_all(bind=engine)

svc = OrderService()


# ------------------- Helpers -------------------
def _tenant_id() -> int:
    tid = request.headers.get("X-Tenant-Id")
    if not tid:
        raise ValueError("missing_tenant")
    return int(tid)


def _json_error(message: str, status: int = 400):
    resp = jsonify({"error": message})
    resp.status_code = status
    return resp


# ------------------- Health -------------------
@app.get("/healthz")
def healthz():
    return {"ok": True}


# ------------------- Auth (username + password, JWT, refresh) -------------------
@app.post("/v1/admin/login")
@limiter.limit(lambda: f"{os.getenv('RATE_LOGIN_MINUTE','10')}/minute; {os.getenv('RATE_LOGIN_HOURLY','50')}/hour")
def admin_login():
    """
    Body: { "username": "owner", "password": "owner123", "restaurant_id": 1 }
    Returns: { access_token, refresh_token, user{...} }
    """
    try:
        body = request.get_json(force=True) or {}
        username = (body.get("username") or "").strip().lower()
        password = (body.get("password") or "")
        restaurant_id = int(body.get("restaurant_id", 0))
        if not username or not password or not restaurant_id:
            return _json_error("missing_fields", 400)

        ua = (request.headers.get("User-Agent") or "")[:200]
        ip = get_remote_address()

        with get_session() as s:
            user = s.execute(
                select(RestaurantUser)
                .where(RestaurantUser.restaurant_id == restaurant_id)
                .where(RestaurantUser.username == username)
                .where(RestaurantUser.is_active.is_(True))
            ).scalar_one_or_none()

            # Generic failure path (timing-safe)
            if not user:
                return _json_error("invalid_credentials", 401)

            # lockout window
            if user.locked_until and dt.utcnow() < user.locked_until:
                return _json_error("account_locked", 423)

            if not verify_password(user.password_hash, password):
                user.failed_attempts += 1
                if user.failed_attempts >= 5:
                    user.locked_until = dt.utcnow() + timedelta(minutes=10)
                    user.failed_attempts = 0
                return _json_error("invalid_credentials", 401)

            # success
            user.failed_attempts = 0
            user.locked_until = None
            user.last_login_at = dt.utcnow()

            rest = s.get(Restaurant, restaurant_id)
            tenant_id = rest.tenant_id if rest else None

            access_jwt, refresh_jwt, jti, r_exp = make_tokens(user, tenant_id)

            s.add(RefreshToken(
                user_id=user.id,
                jti=jti,
                expires_at=r_exp,
                user_agent=ua,
                ip=ip,
            ))

            return jsonify({
                "access_token": access_jwt,
                "refresh_token": refresh_jwt,
                "user": {
                    "email": user.email,
                    "role": user.role,
                    "username": user.username,
                    "restaurant_id": restaurant_id,
                    "tenant_id": tenant_id,
                }
            })
    except Exception as e:
        return _json_error(f"server_error: {e}", 500)


@app.post("/v1/admin/refresh")
def admin_refresh():
    """Body: { refresh_token } -> { access_token }"""
    import jwt
    from auth import SECRET, ISS

    try:
        body = request.get_json(force=True) or {}
        token = (body.get("refresh_token") or "").strip()
        if not token:
            return _json_error("missing_token", 400)

        payload = jwt.decode(token, SECRET, algorithms=["HS256"], issuer=ISS)
        if payload.get("typ") != "refresh":
            return _json_error("invalid_token", 401)

        with get_session() as s:
            row = s.execute(select(RefreshToken).where(RefreshToken.jti == payload["jti"])).scalar_one_or_none()
            if not row or row.revoked or row.expires_at < dt.utcnow():
                return _json_error("invalid_token", 401)

            user = s.get(RestaurantUser, int(payload["sub"]))
            if not user or not user.is_active:
                return _json_error("invalid_user", 401)

            rest = s.get(Restaurant, int(payload["rid"]))
            tenant_id = rest.tenant_id if rest else None

            access_jwt, _, _, _ = make_tokens(user, tenant_id)
            return jsonify({"access_token": access_jwt})
    except Exception as e:
        return _json_error(f"server_error: {e}", 500)


@app.post("/v1/admin/logout")
def admin_logout():
    """Body: { refresh_token } -> { ok: true } (idempotent)"""
    import jwt
    from auth import SECRET, ISS

    try:
        body = request.get_json(force=True) or {}
        token = (body.get("refresh_token") or "").strip()
        if not token:
            return jsonify({"ok": True})

        payload = jwt.decode(token, SECRET, algorithms=["HS256"], issuer=ISS)
        jti = payload.get("jti")
        if not jti:
            return jsonify({"ok": True})

        with get_session() as s:
            row = s.execute(select(RefreshToken).where(RefreshToken.jti == jti)).scalar_one_or_none()
            if row:
                row.revoked = True
        return jsonify({"ok": True})
    except Exception:
        # Swallow errors for idempotent logout
        return jsonify({"ok": True})


@app.get("/v1/admin/me")
@auth_required()  # requires valid Bearer token + tenant match
def admin_me():
    payload = getattr(request, "user", {})
    return jsonify({"user": payload})


# ------------------- Catalog -------------------
@app.get("/v1/catalog")
@license_required()  # require an active subscription
def get_catalog():
    try:
        tenant_id = _tenant_id()
        restaurant_id = int(request.args.get("restaurant_id", "1"))
        data = svc.get_catalog(tenant_id=tenant_id, restaurant_id=restaurant_id)
        return jsonify(data)
    except ValueError as e:
        return _json_error(str(e), 401)
    except Exception as e:
        return _json_error(f"server_error: {e}", 500)


# ------------------- Cart -------------------
@app.post("/v1/cart/update")
@license_required()
def cart_update():
    try:
        tenant_id = _tenant_id()
        body = request.get_json(force=True) or {}
        cart = svc.update_cart(
            tenant_id=tenant_id,
            wa_phone=str(body["wa_phone"]),
            restaurant_id=int(body["restaurant_id"]),
            ops=list(body.get("ops", [])),
        )
        return jsonify(cart)
    except KeyError as e:
        return _json_error(f"missing_field: {e}", 400)
    except ValueError as e:
        return _json_error(str(e), 400)
    except Exception as e:
        return _json_error(f"server_error: {e}", 500)


@app.get("/v1/cart/summary")
@license_required()
def cart_summary():
    try:
        _ = _tenant_id()
        cart_id = int(request.args.get("cart_id"))
        return jsonify(svc.cart_summary(cart_id))
    except (TypeError, ValueError):
        return _json_error("invalid_or_missing_cart_id", 400)
    except Exception as e:
        return _json_error(f"server_error: {e}", 500)


# ------------------- Orders -------------------
@app.post("/v1/order/create")
@license_required(enforce_orders_cap=True)
def order_create():
    try:
        tenant_id = _tenant_id()
        body = request.get_json(force=True) or {}
        order = svc.create_order(
            tenant_id=tenant_id,
            cart_id=int(body["cart_id"]),
            address_id=int(body["delivery_address_id"]),
            notes=body.get("notes"),
        )
        return jsonify(order)
    except KeyError as e:
        return _json_error(f"missing_field: {e}", 400)
    except ValueError as e:
        return _json_error(str(e), 400)
    except Exception as e:
        return _json_error(f"server_error: {e}", 500)


@app.get("/v1/order/status")
@license_required()
def order_status():
    try:
        _ = _tenant_id()
        order_id = int(request.args.get("order_id"))
        return jsonify(svc.order_status(order_id))
    except (TypeError, ValueError):
        return _json_error("invalid_or_missing_order_id", 400)
    except Exception as e:
        return _json_error(f"server_error: {e}", 500)
    


# --- DEBUG: JWT diagnostics (temporary) ---
from auth import parse_bearer  # uses your actual parser

@app.get("/debug/jwt")
def debug_jwt():
    p = parse_bearer()  # returns None on failure
    return {
        "ok": bool(p),
        "payload": p,  # will include sub/rid/tid/role/typ/exp if ok
        "tenant_header": request.headers.get("X-Tenant-Id"),
    }, 200 if p else 401





# ------------------- Admin / KDS -------------------
@app.get("/v1/admin/orders")
@license_required()#@auth_required(("owner", "manager", "support"))  # require JWT + allowed roles
def admin_orders():
    try:
        tenant_id = _tenant_id()
        statuses = request.args.get("status")
        status_list: Optional[List[str]] = statuses.split(",") if statuses else None
        return jsonify(svc.list_orders_admin(tenant_id, status_list))
    except Exception as e:
        return _json_error(f"server_error: {e}", 500)


@app.post("/v1/kitchen/accept")
#@license_required()
@auth_required(("owner", "manager", "kitchen"))
def kitchen_accept():
    try:
        _ = _tenant_id()
        order_id = int((request.get_json(force=True) or {})["order_id"])
        return jsonify(svc.kitchen_accept(order_id))
    except (TypeError, ValueError, KeyError):
        return _json_error("invalid_or_missing_order_id", 400)
    except Exception as e:
        return _json_error(f"server_error: {e}", 500)


@app.post("/v1/kitchen/ready")
@license_required()
@auth_required(("owner", "manager", "kitchen"))
def kitchen_ready():
    try:
        _ = _tenant_id()
        order_id = int((request.get_json(force=True) or {})["order_id"])
        return jsonify(svc.kitchen_ready(order_id))
    except (TypeError, ValueError, KeyError):
        return _json_error("invalid_or_missing_order_id", 400)
    except Exception as e:
        return _json_error(f"server_error: {e}", 500)


# ------------------- Main -------------------
if __name__ == "__main__":
    port = int(os.getenv("API_PORT", "8000"))
    debug = os.getenv("FLASK_DEBUG", "1") == "1"
    app.run(host="0.0.0.0", port=port, debug=debug)
