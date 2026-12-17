"""审计日志写入（§3.3 冻结契约）。"""
from __future__ import annotations

from sqlalchemy.orm import Session

from sso_common.models import AuditLog, utcnow


def write_audit(
    db: Session,
    event_type: str,
    *,
    result: str,
    user_id: int | None = None,
    username: str | None = None,
    service: str | None = None,
    ip: str | None = None,
    detail: str | None = None,
) -> None:
    """写入一条审计日志并提交。

    :param db: SQLAlchemy Session
    :param event_type: 事件类型，取值见契约 §3.7
    :param result: ``success`` 或 ``failure``
    :param detail: 脱敏后的补充说明，禁止写入密码、票据原文、TGC 原文
    """
    db.add(
        AuditLog(
            ts=utcnow(),
            event_type=event_type,
            user_id=user_id,
            username=username,
            service=service,
            ip=ip,
            result=result,
            detail=detail,
        )
    )
    db.commit()
