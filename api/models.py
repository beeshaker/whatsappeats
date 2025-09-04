# api/models.py
from sqlalchemy import (
    Column, BigInteger, Integer, String, Boolean, Date, DateTime, Numeric, Text,
    ForeignKey, JSON, Enum, UniqueConstraint, func
)
from sqlalchemy.orm import relationship
from db import Base

# ---------- SaaS / Tenancy ----------

class Tenant(Base):
    __tablename__ = "tenants"
    id = Column(BigInteger, primary_key=True)
    name = Column(String(120), nullable=False)
    owner_email = Column(String(180))
    created_at = Column(DateTime, server_default=func.now())


class Plan(Base):
    __tablename__ = "plans"
    id = Column(BigInteger, primary_key=True)
    code = Column(String(40), unique=True, nullable=False)
    name = Column(String(80), nullable=False)
    price_cents = Column(Integer, nullable=False)
    currency = Column(String(3), default="KES")
    entitlements_json = Column(JSON, nullable=False)  # {seats, locations, order_cap, features{...}}
    is_active = Column(Boolean, default=True)


class Subscription(Base):
    __tablename__ = "subscriptions"
    id = Column(BigInteger, primary_key=True)
    tenant_id = Column(BigInteger, ForeignKey("tenants.id"), nullable=False)
    plan_id = Column(BigInteger, ForeignKey("plans.id"), nullable=False)
    status = Column(
        Enum("trialing", "active", "past_due", "grace", "suspended", "canceled",
             name="subscription_status"),
        default="trialing",
        nullable=False,
    )
    trial_end = Column(Date)
    current_period_start = Column(Date)
    current_period_end = Column(Date)
    grace_until = Column(Date)
    cancel_at_period_end = Column(Boolean, default=False)
    external_customer_id = Column(String(80))
    created_at = Column(DateTime, server_default=func.now())

    tenant = relationship("Tenant")
    plan = relationship("Plan")


class UsageCounter(Base):
    __tablename__ = "usage_counters"
    id = Column(BigInteger, primary_key=True)
    tenant_id = Column(BigInteger, ForeignKey("tenants.id"), nullable=False)
    period_start = Column(Date, nullable=False)
    period_end = Column(Date, nullable=False)
    orders_count = Column(Integer, default=0)
    wa_messages_count = Column(Integer, default=0)
    active_devices = Column(Integer, default=0)

    __table_args__ = (
        UniqueConstraint("tenant_id", "period_start", "period_end", name="uniq_usage_period"),
    )

# ---------- Restaurant / Admin ----------

class Restaurant(Base):
    __tablename__ = "restaurants"
    id = Column(BigInteger, primary_key=True)
    tenant_id = Column(BigInteger, ForeignKey("tenants.id"), nullable=False)
    name = Column(String(120), nullable=False)
    phone = Column(String(40))
    address = Column(String(200))
    lat = Column(Numeric(9, 6))
    lng = Column(Numeric(9, 6))
    delivery_radius_km = Column(Numeric(4, 1), default=5.0)
    open_hours_json = Column(JSON)
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime, server_default=func.now())


class RestaurantUser(Base):
    __tablename__ = "restaurant_users"
    id = Column(BigInteger, primary_key=True)
    restaurant_id = Column(BigInteger, ForeignKey("restaurants.id"), nullable=False)
    email = Column(String(180), nullable=False)
    username = Column(String(80), nullable=False)             # NEW
    password_hash = Column(String(255), nullable=False)       # NEW
    phone = Column(String(30))
    name = Column(String(120))
    role = Column(Enum("owner", "manager", "kitchen", "support", "delivery", name="role"), nullable=False)
    failed_attempts = Column(Integer, default=0)               # NEW
    locked_until = Column(DateTime)                            # NEW
    last_login_at = Column(DateTime)                           # NEW
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime, server_default=func.now())

    __table_args__ = (
        UniqueConstraint("restaurant_id", "email", name="uniq_rest_email"),
        UniqueConstraint("restaurant_id", "username", name="uniq_rest_username"),
    )

class RefreshToken(Base):
    __tablename__ = "refresh_tokens"
    id = Column(BigInteger, primary_key=True)
    user_id = Column(BigInteger, ForeignKey("restaurant_users.id"), nullable=False)
    jti = Column(String(36), nullable=False, unique=True)
    expires_at = Column(DateTime, nullable=False)
    revoked = Column(Boolean, default=False)
    user_agent = Column(String(200))
    ip = Column(String(64))
    created_at = Column(DateTime, server_default=func.now())
# ---------- Customers / Addresses ----------

class User(Base):
    __tablename__ = "users"
    id = Column(BigInteger, primary_key=True)
    tenant_id = Column(BigInteger, ForeignKey("tenants.id"), nullable=False)
    wa_phone = Column(String(30), unique=True)
    name = Column(String(120))
    created_at = Column(DateTime, server_default=func.now())


class Address(Base):
    __tablename__ = "addresses"
    id = Column(BigInteger, primary_key=True)
    user_id = Column(BigInteger, ForeignKey("users.id"), nullable=False)
    label = Column(String(40))
    line1 = Column(String(255), nullable=False)
    lat = Column(Numeric(9, 6))
    lng = Column(Numeric(9, 6))
    notes = Column(String(200))
    is_default = Column(Boolean, default=False)
    last_used_at = Column(DateTime)
    deleted_at = Column(DateTime)
    created_at = Column(DateTime, server_default=func.now())
    updated_at = Column(DateTime, server_default=func.now(), onupdate=func.now())

# ---------- Menu / Catalog ----------

class MenuSection(Base):
    __tablename__ = "menu_sections"
    id = Column(BigInteger, primary_key=True)
    restaurant_id = Column(BigInteger, ForeignKey("restaurants.id"), nullable=False)
    name = Column(String(80), nullable=False)
    sort_order = Column(Integer, default=0)


class MenuItem(Base):
    __tablename__ = "menu_items"
    id = Column(BigInteger, primary_key=True)
    restaurant_id = Column(BigInteger, ForeignKey("restaurants.id"), nullable=False)
    section_id = Column(BigInteger, ForeignKey("menu_sections.id"))
    name = Column(String(120), nullable=False)
    description = Column(String(400))
    base_price = Column(Numeric(10, 2), nullable=False)
    photo_url = Column(String(300))
    is_available = Column(Boolean, default=True)
    attrs_json = Column(JSON)  # tags: vegetarian, spicy, allergens, etc.


class ItemVariant(Base):
    __tablename__ = "item_variants"
    id = Column(BigInteger, primary_key=True)
    item_id = Column(BigInteger, ForeignKey("menu_items.id"), nullable=False)
    name = Column(String(80), nullable=False)
    price_delta = Column(Numeric(10, 2), default=0)
    is_available = Column(Boolean, default=True)

# ---------- Cart / Orders / Kitchen ----------

class Cart(Base):
    __tablename__ = "carts"
    id = Column(BigInteger, primary_key=True)
    tenant_id = Column(BigInteger, ForeignKey("tenants.id"), nullable=False)
    user_id = Column(BigInteger, ForeignKey("users.id"), nullable=False)
    restaurant_id = Column(BigInteger, ForeignKey("restaurants.id"), nullable=False)
    status = Column(Enum("open", "locked", name="cart_status"), default="open")
    created_at = Column(DateTime, server_default=func.now())


class CartItem(Base):
    __tablename__ = "cart_items"
    id = Column(BigInteger, primary_key=True)
    cart_id = Column(BigInteger, ForeignKey("carts.id"), nullable=False)
    item_id = Column(BigInteger, ForeignKey("menu_items.id"), nullable=False)
    variant_id = Column(BigInteger, ForeignKey("item_variants.id"))
    qty = Column(Integer, nullable=False)
    options_json = Column(JSON)  # e.g., extras, notes
    unit_price = Column(Numeric(10, 2), nullable=False)
    line_total = Column(Numeric(10, 2), nullable=False)


class Order(Base):
    __tablename__ = "orders"
    id = Column(BigInteger, primary_key=True)
    tenant_id = Column(BigInteger, ForeignKey("tenants.id"), nullable=False)
    user_id = Column(BigInteger, ForeignKey("users.id"), nullable=False)
    restaurant_id = Column(BigInteger, ForeignKey("restaurants.id"), nullable=False)
    cart_snapshot_json = Column(JSON)
    amount_subtotal = Column(Numeric(10, 2), nullable=False)
    delivery_fee = Column(Numeric(10, 2), default=0)
    amount_total = Column(Numeric(10, 2), nullable=False)
    currency = Column(String(3), default="KES")
    status = Column(
        Enum(
            "payment_pending", "paid", "accepted", "preparing",
            "ready_for_pickup", "out_for_delivery", "delivered",
            "cancelled", "rejected",
            name="order_status"
        ),
        default="paid",
    )
    delivery_address_id = Column(BigInteger, ForeignKey("addresses.id"))
    notes = Column(String(200))
    created_at = Column(DateTime, server_default=func.now())


class KitchenTicket(Base):
    __tablename__ = "kitchen_tickets"
    id = Column(BigInteger, primary_key=True)
    order_id = Column(BigInteger, ForeignKey("orders.id"), nullable=False, unique=True)
    status = Column(Enum("new", "accepted", "preparing", "ready", name="ticket_status"), default="new")
    accepted_at = Column(DateTime)
    ready_at = Column(DateTime)
