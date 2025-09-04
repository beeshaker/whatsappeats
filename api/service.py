# api/service.py
from __future__ import annotations

from decimal import Decimal
from datetime import datetime
from typing import Any, Dict, List, Optional, Tuple

from sqlalchemy import select
from sqlalchemy.orm import joinedload

from db import get_session
from models import (
    Tenant,
    User,
    Restaurant,
    MenuSection,
    MenuItem,
    ItemVariant,
    Cart,
    CartItem,
    Order,
    KitchenTicket,
    Address,
    UsageCounter,
)


class OrderService:
    # -------- Catalog --------
    def get_catalog(self, tenant_id: int, restaurant_id: int) -> Dict[str, Any]:
        """
        Returns menu sections, items, and variants for a restaurant (available-only).
        """
        with get_session() as s:
            # Sections
            sections = (
                s.execute(
                    select(MenuSection)
                    .where(MenuSection.restaurant_id == restaurant_id)
                    .order_by(MenuSection.sort_order)
                )
                .scalars()
                .all()
            )

            # Items
            items = (
                s.execute(
                    select(MenuItem).where(
                        MenuItem.restaurant_id == restaurant_id,
                        MenuItem.is_available.is_(True),
                    )
                )
                .scalars()
                .all()
            )

            # Variants (only available)
            variants = (
                s.execute(
                    select(ItemVariant)
                    .join(MenuItem, ItemVariant.item_id == MenuItem.id)
                    .where(
                        MenuItem.restaurant_id == restaurant_id,
                        ItemVariant.is_available.is_(True),
                    )
                )
                .scalars()
                .all()
            )

            return {
                "sections": [
                    {"id": x.id, "name": x.name, "sort_order": x.sort_order} for x in sections
                ],
                "items": [
                    {
                        "id": i.id,
                        "section_id": i.section_id,
                        "name": i.name,
                        "desc": i.description,
                        "price": float(i.base_price),
                        "available": bool(i.is_available),
                    }
                    for i in items
                ],
                "variants": [
                    {"id": v.id, "item_id": v.item_id, "name": v.name, "delta": float(v.price_delta)}
                    for v in variants
                ],
            }

    # -------- Internals: user/cart helpers --------
    def _get_or_create_user(self, s, tenant_id: int, wa_phone: str) -> User:
        u = s.execute(select(User).where(User.wa_phone == wa_phone)).scalar_one_or_none()
        if not u:
            u = User(tenant_id=tenant_id, wa_phone=wa_phone, name=wa_phone)
            s.add(u)
            s.flush()
        return u

    def _get_or_create_cart(self, s, tenant_id: int, user_id: int, restaurant_id: int) -> Cart:
        c = (
            s.execute(
                select(Cart).where(
                    Cart.tenant_id == tenant_id,
                    Cart.user_id == user_id,
                    Cart.restaurant_id == restaurant_id,
                    Cart.status == "open",
                )
            )
            .scalar_one_or_none()
        )
        if not c:
            c = Cart(
                tenant_id=tenant_id, user_id=user_id, restaurant_id=restaurant_id, status="open"
            )
            s.add(c)
            s.flush()
        return c

    # -------- Cart ops --------
    def update_cart(
        self,
        tenant_id: int,
        wa_phone: str,
        restaurant_id: int,
        ops: List[Dict[str, Any]],
    ) -> Dict[str, Any]:
        """
        Apply cart operations (add/remove/set_qty) and return a fresh summary.
        ops: [{op: 'add'|'remove'|'set_qty', item_id, variant_id?, qty?, options?}]
        """
        with get_session() as s:
            user = self._get_or_create_user(s, tenant_id, wa_phone)
            cart = self._get_or_create_cart(s, tenant_id, user.id, restaurant_id)

            for op in ops:
                action = op.get("op")
                item_id = int(op["item_id"]) if "item_id" in op else None
                variant_id = int(op["variant_id"]) if op.get("variant_id") else None
                qty = int(op.get("qty", 1))

                if not item_id or action not in ("add", "remove", "set_qty"):
                    continue

                item = s.get(MenuItem, item_id)
                if not item or not item.is_available:
                    # skip unavailable/missing items
                    continue

                # Resolve price
                unit_price = Decimal(item.base_price)
                variant_obj = None
                if variant_id:
                    variant_obj = s.get(ItemVariant, variant_id)
                    if variant_obj and variant_obj.is_available:
                        unit_price += Decimal(variant_obj.price_delta)
                    else:
                        variant_id = None  # ignore invalid variant

                # Find existing line (same item+variant)
                ci = (
                    s.execute(
                        select(CartItem).where(
                            CartItem.cart_id == cart.id,
                            CartItem.item_id == item_id,
                            CartItem.variant_id == variant_id,
                        )
                    )
                    .scalar_one_or_none()
                )

                if action == "add":
                    if ci:
                        ci.qty += qty
                    else:
                        ci = CartItem(
                            cart_id=cart.id,
                            item_id=item_id,
                            variant_id=variant_id,
                            qty=qty,
                            options_json=op.get("options"),
                            unit_price=unit_price,
                            line_total=unit_price * qty,
                        )
                        s.add(ci)

                elif action == "remove":
                    if ci:
                        s.delete(ci)

                elif action == "set_qty":
                    if ci:
                        ci.qty = max(1, qty)

                # Recalculate
                if ci:
                    ci.unit_price = unit_price
                    ci.line_total = unit_price * ci.qty

            return self.cart_summary(cart.id)

    def cart_summary(self, cart_id: int) -> Dict[str, Any]:
        """
        Compute a summary for the given cart (subtotal, delivery fee = 0 for MVP).
        """
        with get_session() as s:
            rows = (
                s.execute(
                    select(CartItem, MenuItem, ItemVariant)
                    .join(MenuItem, CartItem.item_id == MenuItem.id)
                    .join(ItemVariant, CartItem.variant_id == ItemVariant.id, isouter=True)
                    .where(CartItem.cart_id == cart_id)
                )
                .all()
            )

            lines: List[Dict[str, Any]] = []
            subtotal = Decimal(0)

            for ci, mi, vi in rows:
                line_total = Decimal(ci.line_total)
                subtotal += line_total
                lines.append(
                    {
                        "name": mi.name,
                        "variant": vi.name if vi else None,
                        "qty": ci.qty,
                        "unit_price": float(ci.unit_price),
                        "line_total": float(line_total),
                    }
                )

            delivery_fee = Decimal(0)  # MVP: no delivery calc yet
            total = subtotal + delivery_fee

            return {
                "cart_id": cart_id,
                "items": lines,
                "amount_subtotal": float(subtotal),
                "delivery_fee": float(delivery_fee),
                "amount_total": float(total),
            }

    # -------- Orders --------
    def create_order(
        self, tenant_id: int, cart_id: int, address_id: int, notes: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        Lock the cart, create an order (COD-style → status='paid'), create a kitchen ticket,
        increment usage counter, and return order info.
        """
        from .licensing import get_or_create_usage  # local import to avoid cycles

        with get_session() as s:
            cart = s.get(Cart, cart_id)
            if not cart or cart.status != "open":
                raise ValueError("invalid cart")

            # Snapshot current cart
            summary = self.cart_summary(cart_id)

            o = Order(
                tenant_id=tenant_id,
                user_id=cart.user_id,
                restaurant_id=cart.restaurant_id,
                cart_snapshot_json=summary,
                amount_subtotal=summary["amount_subtotal"],
                delivery_fee=summary["delivery_fee"],
                amount_total=summary["amount_total"],
                status="paid",  # MVP behaves like COD
                delivery_address_id=address_id,
                notes=notes,
            )
            s.add(o)
            s.flush()

            # Lock cart
            cart.status = "locked"

            # Kitchen ticket
            s.add(KitchenTicket(order_id=o.id, status="new"))

            # Usage metering
            usage = get_or_create_usage(s, tenant_id)
            usage.orders_count += 1

            return {"order_id": o.id, "status": o.status, "amount_total": float(o.amount_total)}

    def order_status(self, order_id: int) -> Dict[str, Any]:
        with get_session() as s:
            o = s.get(Order, order_id)
            return {"order_id": order_id, "status": o.status if o else "not_found"}

    # -------- KDS actions --------
    def kitchen_accept(self, order_id: int) -> Dict[str, Any]:
        with get_session() as s:
            o = s.get(Order, order_id)
            kt = (
                s.query(KitchenTicket)
                .filter(KitchenTicket.order_id == order_id)
                .first()
            )
            if not o or not kt:
                return {"ok": False}
            o.status = "accepted"
            kt.status = "accepted"
            kt.accepted_at = datetime.utcnow()
            return {"ok": True}

    def kitchen_ready(self, order_id: int) -> Dict[str, Any]:
        with get_session() as s:
            o = s.get(Order, order_id)
            kt = (
                s.query(KitchenTicket)
                .filter(KitchenTicket.order_id == order_id)
                .first()
            )
            if not o or not kt:
                return {"ok": False}
            o.status = "ready_for_pickup"
            kt.status = "ready"
            kt.ready_at = datetime.utcnow()
            return {"ok": True}

    # -------- Admin listing --------
    def list_orders_admin(
        self, tenant_id: int, status: Optional[List[str]] = None
    ) -> List[Dict[str, Any]]:
        """
        For Streamlit admin: return recent orders with light-weight item summaries.
        """
        with get_session() as s:
            q = s.query(Order).filter(Order.tenant_id == tenant_id)
            if status:
                q = q.filter(Order.status.in_(status))
            q = q.order_by(Order.id.desc()).limit(50)

            out: List[Dict[str, Any]] = []
            for o in q.all():
                items = []
                snap = o.cart_snapshot_json or {}
                for li in snap.get("items", []):
                    items.append(
                        {"qty": li.get("qty"), "name": li.get("name"), "variant": li.get("variant")}
                    )
                out.append(
                    {
                        "id": o.id,
                        "status": o.status,
                        "amount_total": float(o.amount_total),
                        "items": items,
                        "created_at": o.created_at.isoformat() if o.created_at else None,
                    }
                )
            return out
