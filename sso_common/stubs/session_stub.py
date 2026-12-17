"""M4 会话与单点登出 · 桩实现（签名与 §3.6 完全一致）。

``resolve_tgc``：未带 TGC 时返回 None，带了任意非空 TGC 时返回一条假会话，
使 M2/M3/M4 的独立开发链路都能跑通。
"""
from __future__ import annotations

from datetime import timedelta
from urllib.parse import quote

from fastapi import APIRouter, Depends, Form, Request
from fastapi.responses import JSONResponse, RedirectResponse
from sqlalchemy.orm import Session

from sso_common import config
from sso_common.audit import write_audit
from sso_common.db import get_db
from sso_common.devkit import render
from sso_common.errors import CSRFError, SessionError, TicketError
from sso_common.models import AppSession, TgcSession, utcnow
from sso_common.security import gen_token, make_csrf_token, sha256_hex, verify_csrf_token

router = APIRouter()


def create_tgc_session(
    db: Session, *, user_id: int, ip: str, user_agent: str
) -> tuple[str, TgcSession]:
    """创建全局会话：返回 (原始 TGC, 会话行)，DB 只存哈希。"""
    raw_tgc = gen_token(32)
    now = utcnow()
    session = TgcSession(
        tgc_hash=sha256_hex(raw_tgc),
        user_id=user_id,
        created_at=now,
        last_active_at=now,
        expires_at=now + timedelta(seconds=config.TGC_TTL),
        ip=ip,
        user_agent=user_agent[:255],
        revoked=False,
    )
    db.add(session)
    db.commit()
    db.refresh(session)
    return raw_tgc, session


def resolve_tgc(db: Session, raw_tgc: str | None) -> TgcSession | None:
    """桩实现：未携带 TGC 返回 None，否则返回一条有效假会话。"""
    if not raw_tgc:
        return None
    now = utcnow()
    return TgcSession(
        id=1,
        tgc_hash=sha256_hex(raw_tgc),
        user_id=1,
        created_at=now,
        last_active_at=now,
        expires_at=now + timedelta(seconds=config.TGC_TTL),
        ip="127.0.0.1",
        user_agent="stub",
        revoked=False,
    )


def register_app_session(
    db: Session, *, tgc_session_id: int, user_id: int, service: str, ip: str
) -> str:
    """登记局部会话并返回原始 sid（桩实现直接返回随机串）。"""
    sid = gen_token(16)
    now = utcnow()
    db.add(
        AppSession(
            sid=sid,
            service=service,
            user_id=user_id,
            tgc_session_id=tgc_session_id,
            created_at=now,
            expires_at=now + timedelta(seconds=config.APP_SESSION_TTL),
            ip=ip,
            revoked=False,
        )
    )
    db.commit()
    return sid


def logout(db: Session, *, tgc_session_id: int, ip: str) -> list[str]:
    """桩实现：不修改数据库，返回空通知列表。"""
    _ = (db, tgc_session_id, ip)
    return []


def list_user_sessions(db: Session, *, user_id: int) -> dict:
    """桩实现：返回空列表结构。"""
    _ = (db, user_id)
    return {"tgc": [], "apps": []}


def revoke_session(
    db: Session, *, user_id: int, kind: str, session_id: int, ip: str
) -> list[str]:
    """桩实现：kind 非法时抛 SESSION_NOT_FOUND，否则返回空列表。"""
    _ = (db, user_id, session_id, ip)
    if kind not in ("tgc", "app"):
        raise SessionError("SESSION_NOT_FOUND")
    return []


def build_callback_url(service: str, ticket: str) -> str:
    """返回 ``f'{service}{CALLBACK_PATH}?ticket={ticket}'``。"""
    return f"{service}{config.CALLBACK_PATH}?ticket={ticket}"


# ---------------------------------------------------------------------------
# 桩路由（供 idp/main.py 在 M4 尚未交付时回退使用）
# ---------------------------------------------------------------------------


def _client_ip(request: Request) -> str:
    return request.client.host if request.client else "unknown"


def _csrf_token_for(request: Request) -> tuple[str, bool]:
    token = request.cookies.get(config.CSRF_COOKIE)
    if token and verify_csrf_token(token):
        return token, False
    return make_csrf_token(), True


def _attach_csrf(response, token: str, need_set: bool):  # noqa: ANN001, ANN202
    if need_set:
        response.set_cookie(
            config.CSRF_COOKIE, token, httponly=True, samesite="lax", path="/"
        )
    return response


def _service_query(service: str) -> str:
    return f"?service={quote(service, safe='')}" if service else ""


def _current_user(db: Session, tgc: TgcSession) -> dict:
    from sso_common.stubs import auth_stub

    user = auth_stub.get_user(db, tgc.user_id)
    if user is not None:
        return auth_stub.to_public_dict(user)
    return {
        "id": tgc.user_id,
        "username": "alice",
        "email": "alice@example.com",
        "display_name": "alice",
        "role": "user",
    }


def _login_page(request: Request, service: str, error: str | None, username: str, status_code: int):
    token, need_set = _csrf_token_for(request)
    response = render(
        request,
        "login.html",
        {
            "service": service,
            "csrf_token": token,
            "error": error,
            "username": username,
            "register_url": "/register" + _service_query(service),
        },
        status_code=status_code,
    )
    return _attach_csrf(response, token, need_set)


@router.get("/login")
def login_page(
    request: Request,
    service: str | None = None,
    renew: str | None = None,
    db: Session = Depends(get_db),
):
    from sso_common.stubs import protocol_stub

    ip = _client_ip(request)
    if service:
        try:
            service = protocol_stub.normalize_service(service)
        except TicketError as exc:
            write_audit(db, "SERVICE_REJECTED", result="failure", service=service, ip=ip)
            return render(
                request,
                "error.html",
                {"code": exc.code, "message": exc.message, "back_url": None},
                status_code=400,
            )
    else:
        service = ""

    tgc = resolve_tgc(db, request.cookies.get(config.TGC_COOKIE))
    if tgc is not None and renew != "true":
        if service:
            ticket = protocol_stub.issue_service_ticket(
                db, tgc_session_id=tgc.id, user_id=tgc.user_id, service=service
            )
            return RedirectResponse(build_callback_url(service, ticket), status_code=302)
        return RedirectResponse("/portal", status_code=302)

    return _login_page(request, service, None, "", 200)


@router.post("/login")
def login_submit(
    request: Request,
    username: str = Form(""),
    password: str = Form(""),
    service: str = Form(""),
    csrf_token: str = Form(""),
    db: Session = Depends(get_db),
):
    from sso_common.stubs import auth_stub, protocol_stub

    ip = _client_ip(request)
    try:
        protocol_stub.enforce_csrf(request, csrf_token)
    except CSRFError:
        return _login_page(request, service, "CSRF 校验失败，请刷新页面重试", username, 403)

    if service:
        try:
            service = protocol_stub.normalize_service(service)
        except TicketError as exc:
            write_audit(db, "SERVICE_REJECTED", result="failure", service=service, ip=ip)
            return render(
                request,
                "error.html",
                {"code": exc.code, "message": exc.message, "back_url": None},
                status_code=400,
            )

    try:
        user = auth_stub.authenticate(db, username=username, password=password, ip=ip)
    except Exception as exc:  # AuthError（桩恒成功，这里仅作兜底）
        message = getattr(exc, "message", "用户名或密码错误")
        return _login_page(request, service, message, username, 401)

    raw_tgc, tgc = create_tgc_session(
        db,
        user_id=user.id,
        ip=ip,
        user_agent=request.headers.get("user-agent", "")[:255],
    )
    if service:
        ticket = protocol_stub.issue_service_ticket(
            db, tgc_session_id=tgc.id, user_id=user.id, service=service
        )
        location = build_callback_url(service, ticket)
    else:
        location = "/portal"

    response = RedirectResponse(location, status_code=302)
    response.set_cookie(
        config.TGC_COOKIE,
        raw_tgc,
        max_age=config.TGC_TTL,
        httponly=True,
        samesite="lax",
        path="/",
    )
    return response


@router.get("/logout")
def logout_view(
    request: Request,
    service: str | None = None,
    db: Session = Depends(get_db),
):
    from sso_common.stubs import protocol_stub

    ip = _client_ip(request)
    tgc = resolve_tgc(db, request.cookies.get(config.TGC_COOKIE))
    if tgc is not None:
        logout(db, tgc_session_id=tgc.id, ip=ip)
        write_audit(db, "LOGOUT", result="success", user_id=tgc.user_id, ip=ip)

    location = "/logout/done"
    if service and protocol_stub.is_service_allowed(service):
        location = service.rstrip("/")
    response = RedirectResponse(location, status_code=302)
    response.delete_cookie(config.TGC_COOKIE, path="/")
    return response


@router.get("/logout/done")
def logout_done(request: Request):
    return render(
        request,
        "logout_done.html",
        {"apps": config.APPS, "login_url": "/login"},
    )


@router.get("/portal")
def portal(
    request: Request,
    msg: str | None = None,
    db: Session = Depends(get_db),
):
    tgc = resolve_tgc(db, request.cookies.get(config.TGC_COOKIE))
    if tgc is None:
        return RedirectResponse("/login", status_code=302)
    token, need_set = _csrf_token_for(request)
    sessions = list_user_sessions(db, user_id=tgc.user_id)
    response = render(
        request,
        "portal.html",
        {
            "user": _current_user(db, tgc),
            "tgc_sessions": sessions["tgc"],
            "app_sessions": sessions["apps"],
            "csrf_token": token,
            "msg": msg,
            "error": None,
            "apps": config.APPS,
            "password_changed": msg == "password_changed",
        },
    )
    return _attach_csrf(response, token, need_set)


@router.get("/api/me")
def api_me(request: Request, db: Session = Depends(get_db)):
    tgc = resolve_tgc(db, request.cookies.get(config.TGC_COOKIE))
    if tgc is None:
        return JSONResponse({"authenticated": False}, status_code=200)
    return JSONResponse(
        {
            "authenticated": True,
            "user": _current_user(db, tgc),
            "tgc_session_id": tgc.id,
        },
        status_code=200,
    )


@router.get("/api/sessions")
def api_sessions(request: Request, db: Session = Depends(get_db)):
    tgc = resolve_tgc(db, request.cookies.get(config.TGC_COOKIE))
    if tgc is None:
        raise SessionError("UNAUTHENTICATED")
    return JSONResponse(list_user_sessions(db, user_id=tgc.user_id), status_code=200)


@router.post("/api/sessions/{kind}/{session_id}/revoke")
def api_revoke(
    request: Request,
    kind: str,
    session_id: int,
    csrf_token: str = Form(""),
    db: Session = Depends(get_db),
):
    from sso_common.stubs import protocol_stub

    tgc = resolve_tgc(db, request.cookies.get(config.TGC_COOKIE))
    if tgc is None:
        raise SessionError("UNAUTHENTICATED")
    protocol_stub.enforce_csrf(request, csrf_token)
    revoke_session(db, user_id=tgc.user_id, kind=kind, session_id=session_id, ip=_client_ip(request))
    return RedirectResponse("/portal", status_code=302)
