# api/licensing.py
import datetime as dt
from functools import wraps
from flask import request, jsonify
from db import get_session
from models import Subscription, Plan, UsageCounter

# Simple cache to avoid hitting DB on every request
CACHE = {}

def _snapshot(tenant_id: int):
    """
    Load subscription + plan snapshot for a tenant (cached for 5 minutes).
    """
    now = dt.datetime.utcnow()
    exp, snap = CACHE.get(tenant_id, (None, None))

    if not exp or now > exp:
        with get_session() as s:
            sub = (
                s.query(Subscription)
                .filter(Subscription.tenant_id == tenant_id)
                .order_by(Subscription.id.desc())
                .first()
            )
            plan = s.get(Plan, sub.plan_id) if sub else None

            status = sub.status if sub else "suspended"
            today = dt.date.today()

            # Handle expiry
            if sub and sub.current_period_end and today > sub.current_period_end:
                if sub.grace_until and today <= sub.grace_until:
                    status = "past_due"
                else:
                    status = "suspended"

            ents = plan.entitlements_json if plan else {"order_cap": 0, "features": {}}
            snap = {
                "status": status,
                "ents": ents,
                "plan": plan.code if plan else "NONE",
                "sub": {"id": sub.id if sub else None},
            }

        # Cache for 5 minutes
        CACHE[tenant_id] = (now + dt.timedelta(minutes=5), snap)

    return snap


def get_or_create_usage(s, tenant_id: int):
    """
    Ensure usage counter exists for current billing period.
    """
    today = dt.date.today()
    start = today.replace(day=1)

    if start.month == 12:
        end = start.replace(year=start.year + 1, month=1)
    else:
        end = start.replace(month=start.month + 1)

    row = (
        s.query(UsageCounter)
        .filter(
            UsageCounter.tenant_id == tenant_id,
            UsageCounter.period_start == start,
            UsageCounter.period_end == end,
        )
        .first()
    )

    if not row:
        row = UsageCounter(
            tenant_id=tenant_id,
            period_start=start,
            period_end=end,
            orders_count=0,
        )
        s.add(row)
        s.flush()

    return row


def license_required(feature: str = None, enforce_orders_cap: bool = False):
    """
    Decorator to enforce licensing on API routes.
    - feature: require a specific feature flag in plan.entitlements_json["features"]
    - enforce_orders_cap: block if tenant has exceeded order_cap
    """

    def deco(fn):
        @wraps(fn)
        def wrapper(*args, **kwargs):
            tenant_id = request.headers.get("X-Tenant-Id")
            if not tenant_id:
                return jsonify({"error": "missing_tenant"}), 401

            tenant_id = int(tenant_id)
            snap = _snapshot(tenant_id)

            if snap["status"] in ("suspended", "canceled"):
                return jsonify({"error": "subscription_inactive"}), 402

            if feature:
                if not snap["ents"].get("features", {}).get(feature, False):
                    return jsonify({"error": "feature_not_in_plan"}), 403

            if enforce_orders_cap and request.method == "POST":
                with get_session() as s:
                    usage = get_or_create_usage(s, tenant_id)
                    if usage.orders_count >= snap["ents"].get("order_cap", 0):
                        return jsonify({"error": "order_cap_reached"}), 403

            return fn(*args, **kwargs)

        return wrapper

    return deco
