"""M3 协议与安全 · 桩实现（签名与 §3.6 完全一致）。

提供 service 白名单校验、票据桩、CSRF 桩与 /serviceValidate 桩路由。
"""
from __future__ import annotations

from dataclasses import dataclass
from hmac import compare_digest
from urllib.parse import urlparse

from fastapi import APIRouter, Depends, Request
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session

from sso_common import config
from sso_common.db import get_db
from sso_common.errors import CSRFError, TicketError
from sso_common.security import (
    gen_token,
    make_csrf_token,
    verify_csrf_token,
)

router = APIRouter()


@dataclass
class ValidatedTicket:
    user_id: int
    username: str
    tgc_session_id: int
    service: str


def normalize_service(service: str | None) -> str:
    """去尾斜杠并做白名单校验；不合法抛 ``TicketError(INVALID_SERVICE)``。"""
    if not service or not isinstance(service, str):
        raise TicketError("INVALID_SERVICE")
    candidate = service.strip().rstrip("/")
    if not candidate:
        raise TicketError("INVALID_SERVICE")
    parsed = urlparse(candidate)
    if parsed.scheme not in ("http", "https") or not parsed.netloc:
        raise TicketError("INVALID_SERVICE")
    if candidate not in config.SERVICE_WHITELIST:
        raise TicketError("INVALID_SERVICE")
    return candidate


def is_service_allowed(service: str | None) -> bool:
    try:
        normalize_service(service)
    except TicketError:
        return False
    return True


def issue_service_ticket(
    db: Session, *, tgc_session_id: int, user_id: int, service: str
) -> str:
    """桩实现：返回 ``ST-stub-<rand>``。"""
    normalize_service(service)
    return f"ST-stub-{gen_token(18)}"


def validate_service_ticket(db: Session, *, ticket: str, service: str, ip: str):
    """桩实现：校验 service 合法与票据格式，返回固定 alice 票据。"""
    normalized = normalize_service(service)
    if not ticket or not isinstance(ticket, str) or not ticket.startswith("ST-"):
        raise TicketError("INVALID_TICKET")
    return ValidatedTicket(
        user_id=1,
        username="alice",
        tgc_session_id=1,
        service=normalized,
    )


def issue_csrf(request: Request, response) -> str:  # noqa: ANN001
    """确保 SSO_CSRF Cookie 存在（HttpOnly），返回可注入模板的 token。"""
    existing = request.cookies.get(config.CSRF_COOKIE)
    if existing and verify_csrf_token(existing):
        return existing
    token = make_csrf_token()
    response.set_cookie(
        config.CSRF_COOKIE,
        token,
        httponly=True,
        samesite="lax",
        path="/",
    )
    return token


def enforce_csrf(request: Request, submitted_token: str | None) -> None:
    """双提交 Cookie + 签名校验；失败抛 ``CSRFError``。"""
    cookie_token = request.cookies.get(config.CSRF_COOKIE)
    if not submitted_token or not cookie_token:
        raise CSRFError("CSRF_INVALID")
    if not compare_digest(str(submitted_token), str(cookie_token)):
        raise CSRFError("CSRF_INVALID")
    if not verify_csrf_token(submitted_token):
        raise CSRFError("CSRF_INVALID")


@router.get("/serviceValidate")
def service_validate(
    request: Request,
    service: str | None = None,
    ticket: str | None = None,
    db: Session = Depends(get_db),
):
    """桩实现：返回 CAS 风格 JSON。"""
    from sso_common.stubs import auth_stub, session_stub

    ip = request.client.host if request.client else "unknown"
    try:
        validated = validate_service_ticket(
            db, ticket=ticket or "", service=service or "", ip=ip
        )
    except TicketError as exc:
        return JSONResponse({"ok": False, "error": exc.code}, status_code=200)

    sid = session_stub.register_app_session(
        db,
        tgc_session_id=validated.tgc_session_id,
        user_id=validated.user_id,
        service=validated.service,
        ip=ip,
    )
    user = auth_stub.get_user(db, validated.user_id)
    if user is not None:
        public_user = auth_stub.to_public_dict(user)
    else:
        public_user = {
            "id": validated.user_id,
            "username": validated.username,
            "email": f"{validated.username}@example.com",
            "display_name": validated.username,
            "role": "user",
        }
    return JSONResponse({"ok": True, "user": public_user, "sid": sid}, status_code=200)
