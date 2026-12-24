import os
import sys
import random
from datetime import datetime, timedelta

# Чтобы работали импорты app.* при запуске из корня
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.database import SessionLocal, engine
from app.models import Base, User, Measurement
from passlib.context import CryptContext

Base.metadata.create_all(bind=engine)
pwd = CryptContext(schemes=["bcrypt"], deprecated="auto")
db = SessionLocal()

# 1. Пользователи (4 роли)
if db.query(User).count() == 0:
    users = [
        ("admin", "admin123", "admin"),
        ("dispatcher", "disp123", "dispatcher"),
        ("analyst", "anal123", "analyst"),
        ("auditor", "aud123", "auditor"),
    ]
    for uname, pw, role in users:
        db.add(User(username=uname, password_hash=pwd.hash(pw), role=role))
    db.commit()
    print("Созданы пользователи:", [u[0] for u in users])
else:
    print("Пользователи уже есть:", [u.username for u in db.query(User).all()])

# 2. Замеры времени доступа
TYPES = ["order", "route", "tracking", "document"]
SOURCES = ["sqlite", "cache", "file"]

if db.query(Measurement).count() == 0:
    for _ in range(500):
        dt = random.choice(TYPES)
        src = random.choice(SOURCES)
        r = random.random()
        if r < 0.80:
            ms = random.uniform(5, 150)
        elif r < 0.95:
            ms = random.uniform(150, 500)
        else:
            ms = random.uniform(500, 3000)
        db.add(Measurement(
            data_type=dt,
            source=src,
            elapsed_ms=round(ms, 2),
            threshold_ms=200.0,
            is_slow=1 if ms > 200.0 else 0,
            user_id=random.randint(1, 4),
            created_at=datetime.utcnow() - timedelta(days=random.randint(0, 30))
        ))
    db.commit()
    print("Создано 500 замеров")
else:
    print("Замеры уже есть:", db.query(Measurement).count())

db.close()