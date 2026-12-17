"""SQLAlchemy 表模型（§3.2 冻结契约）。

五张表：users / tgc_sessions / service_tickets / app_sessions / audit_logs。
所有模块只读引用，不得增删字段或修改类型。
"""
from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import (
    Boolean,
    Column,
    DateTime,
    ForeignKey,
    Integer,
    String,
    Text,
)
from sqlalchemy.orm import declarative_base

Base = declarative_base()


def utcnow() -> datetime:
    """返回无时区的 UTC 当前时间，与 SQLite 的 DateTime 存储保持一致。"""
    return datetime.now(timezone.utc).replace(tzinfo=None)


class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True)
    username = Column(String(64), unique=True, index=True, nullable=False)
    email = Column(String(255), unique=True, index=True, nullable=False)
    password_hash = Column(String(255), nullable=False)
    display_name = Column(String(64), nullable=True)
    role = Column(String(16), nullable=False, default="user")
    is_active = Column(Boolean, nullable=False, default=True)
    failed_attempts = Column(Integer, nullable=False, default=0)
    locked_until = Column(DateTime, nullable=True)
    last_login_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, nullable=False, default=utcnow)
    updated_at = Column(DateTime, nullable=False, default=utcnow, onupdate=utcnow)


class TgcSession(Base):
    __tablename__ = "tgc_sessions"

    id = Column(Integer, primary_key=True)
    tgc_hash = Column(String(64), unique=True, index=True, nullable=False)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    created_at = Column(DateTime, nullable=False, default=utcnow)
    last_active_at = Column(DateTime, nullable=False, default=utcnow)
    expires_at = Column(DateTime, nullable=False)
    ip = Column(String(64), nullable=True)
    user_agent = Column(String(255), nullable=True)
    revoked = Column(Boolean, nullable=False, default=False)
    revoked_at = Column(DateTime, nullable=True)


class ServiceTicket(Base):
    __tablename__ = "service_tickets"

    id = Column(Integer, primary_key=True)
    ticket_hash = Column(String(64), unique=True, index=True, nullable=False)
    tgc_session_id = Column(Integer, ForeignKey("tgc_sessions.id"), nullable=False)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    service = Column(String(255), nullable=False)
    issued_at = Column(DateTime, nullable=False, default=utcnow)
    expires_at = Column(DateTime, nullable=False)
    consumed_at = Column(DateTime, nullable=True)
    consumed_ip = Column(String(64), nullable=True)


class AppSession(Base):
    __tablename__ = "app_sessions"

    id = Column(Integer, primary_key=True)
    sid = Column(String(64), unique=True, index=True, nullable=False)
    service = Column(String(255), nullable=False)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    tgc_session_id = Column(Integer, ForeignKey("tgc_sessions.id"), nullable=False)
    created_at = Column(DateTime, nullable=False, default=utcnow)
    expires_at = Column(DateTime, nullable=False)
    ip = Column(String(64), nullable=True)
    revoked = Column(Boolean, nullable=False, default=False)
    revoked_at = Column(DateTime, nullable=True)


class AuditLog(Base):
    __tablename__ = "audit_logs"

    id = Column(Integer, primary_key=True)
    ts = Column(DateTime, nullable=False, default=utcnow)
    event_type = Column(String(32), nullable=False)
    user_id = Column(Integer, nullable=True)
    username = Column(String(64), nullable=True)
    service = Column(String(255), nullable=True)
    ip = Column(String(64), nullable=True)
    result = Column(String(16), nullable=False)
    detail = Column(Text, nullable=True)
