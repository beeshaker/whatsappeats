import os, uuid, datetime as dt
from functools import wraps
from typing import Optional, Tuple

import jwt
from argon2 import PasswordHasher, exceptions as argon_exc
from flask import request, jsonify

from db import get_session
from models import RestaurantUser, RefreshToken, Restaurant

PH = PasswordHasher(time_cost=2, memory_cost=102400, parallelism=8)  # Argon2id defaults tuned

SECRET = os.getenv("SECRET_KEY", "dev-secret-change-me")
ISS = os.getenv("JWT_ISS", "whatsapp-eats")
ACCESS_TTL_MIN = int(os.getenv("ACCESS_TTL_MIN", "20"))
REFRESH_TTL_DAYS = int(os.getenv("REFRESH_TTL_DAYS", "30"))

def _now():
    return dt.datetime.utcnow()

def make_tokens(user: RestaurantUser, tenant_id: int) -> Tuple[str, str, str, dt.datetime]:
    """Return (access_jwt, refresh_jwt, refresh_jti, refresh_exp)."""
    now = _now()
    access_exp = now + dt.timedelta(minutes=ACCESS_TTL_MIN)
    refresh_exp = now + dt.timedelta(days=REFRESH_TTL_DAYS)
    jti = str(uuid.uuid4())

    access_payload = {
        "sub": str(user.id),
        "rid": user.restaurant_id,
        "tid": tenant_id,
        "role": user.role,
        "iss": ISS,
        "iat": int(now.timestamp()),
        "exp": int(access_exp.timestamp()),
        "typ": "access",
    }
    refresh_payload = {
        "sub": str(user.id),
        "rid": user.restaurant_id,
        "tid": tenant_id,
        "iss": ISS,
        "iat": int(now.timestamp()),
        "exp": int(refresh_exp.timestamp()),
        "jti": jti,
        "typ": "refresh",
    }
    access_jwt = jwt.encode(access_payload, SECRET, algorithm="HS256")
    refresh_jwt = jwt.encode(refresh_payload, SECRET, algorithm="HS256")
    return access_jwt, refresh_jwt, jti, refresh_exp

def hash_password(plain: str) -> str:
    return PH.hash(plain)

def verify_password(hash_: str, plain: str) -> bool:
    try:
        return PH.verify(hash_, plain)
    except argon_exc.VerifyMismatchError:
        return False

def parse_bearer() -> Optional[dict]:
    auth = request.headers.get("Authorization", "")
    if not auth.startswith("Bearer "):
        return None
    token = auth.split(" ", 1)[1].strip()
    try:
        payload = jwt.decode(token, SECRET, algorithms=["HS256"], issuer=ISS)
        if payload.get("typ") != "access":
            return None
        return payload
    except jwt.PyJWTError:
        return None

def auth_required(roles: Optional[tuple] = None):
    """Decorator to enforce JWT on endpoints. Optionally restrict to roles."""
    def deco(fn):
        @wraps(fn)
        def wrapper(*args, **kwargs):
            payload = parse_bearer()
            if not payload:
                return jsonify({"error": "unauthorized"}), 401

            # Optional role check
            if roles and payload.get("role") not in roles:
                return jsonify({"error": "forbidden"}), 403

            # X-Tenant-Id must match token.tid (defense-in-depth)
            hdr_tid = request.headers.get("X-Tenant-Id")
            if not hdr_tid or int(hdr_tid) != int(payload.get("tid", -1)):
                return jsonify({"error": "tenant_mismatch"}), 401

            # attach payload for view functions if needed
            request.user = payload
            return fn(*args, **kwargs)
        return wrapper
    return deco
