from sqlalchemy import Column, Integer, String, Float, DateTime, ForeignKey
from datetime import datetime
from app.database import Base

class User(Base):
    __tablename__ = "users"
    id = Column(Integer, primary_key=True, index=True)
    username = Column(String(50), unique=True, nullable=False)
    password_hash = Column(String(200), nullable=False)
    role = Column(String(20), default="dispatcher")  # admin, dispatcher, analyst, auditor

class Measurement(Base):
    __tablename__ = "measurements"
    id = Column(Integer, primary_key=True, index=True)
    data_type = Column(String(50), nullable=False)     # order, route, tracking, document
    source = Column(String(50), nullable=False)        # sqlite, redis, file
    elapsed_ms = Column(Float, nullable=False)
    threshold_ms = Column(Float, default=200.0)
    is_slow = Column(Integer, default=0)
    user_id = Column(Integer, ForeignKey("users.id"))
    created_at = Column(DateTime, default=datetime.utcnow)

class AuditLog(Base):
    __tablename__ = "audit_log"
    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer)
    action = Column(String(100))
    details = Column(String(500))
    created_at = Column(DateTime, default=datetime.utcnow)