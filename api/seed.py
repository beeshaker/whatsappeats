from argon2 import PasswordHasher
from sqlalchemy import select
from db import get_session
from models import RestaurantUser

PH = PasswordHasher()

with get_session() as s:
    users = s.execute(select(RestaurantUser)).scalars().all()
    for u in users:
        if not u.username:
            u.username = f"user{u.id}"
        if not u.password_hash:
            u.password_hash = PH.hash("changeme123")
