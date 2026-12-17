"""M2 用户与认证 · 桩实现（签名与 §3.6 完全一致）。

仅供其他模块在 M2 未完成时独立联调；M2 交付后由 idp.auth.service 替换。
"""
from __future__ import annotations

from urllib.parse import quote

from fastapi import APIRouter, Depends, Form, Request
from fastapi.responses import RedirectResponse
from sqlalchemy.orm import Session

from sso_common import config
from sso_common.audit import write_audit
from sso_common.db import get_db
from sso_common.devkit import render
from sso_common.errors import AuthError, CSRFError, SessionError, TicketError
from sso_common.models import User, utcnow
from sso_common.security import (
    hash_password,
    make_csrf_token,
    verify_csrf_token,
)

router = APIRouter()


def validate_password_strength(password: str) -> list[str]:
    """桩实现：不做强度限制，恒返回空列表。"""
    return []


def register_user(db: Session, *, username: str, email: str, password: str, ip: str) -> User:
    """桩实现：最小化落库，重复校验后直接创建用户。"""
    if db.query(User).filter(User.username == username).first() is not None:
        raise AuthError("USER_EXISTS")
    if db.query(User).filter(User.email == email).first() is not None:
        raise AuthError("EMAIL_EXISTS")
    if validate_password_strength(password):
        raise AuthError("WEAK_PASSWORD")
    user = User(
        username=username,
        email=email,
        password_hash=hash_password(password),
        display_name=username,
        role="user",
        is_active=True,
        failed_attempts=0,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    write_audit(db, "REGISTER", result="success", user_id=user.id, username=username, ip=ip)
    return user


def _stub_alice(db: Session) -> User:
    user = db.query(User).filter(User.username == "alice").first()
    if user is not None:
        return user
    return User(
        id=1,
        username="alice",
        email="alice@example.com",
        password_hash="stub",
        display_name="alice",
        role="user",
        is_active=True,
        failed_attempts=0,
    )


def authenticate(db: Session, *, username: str, password: str, ip: str) -> User:
    """桩实现：恒成功返回 alice。"""
    user = _stub_alice(db)
    write_audit(db, "LOGIN_SUCCESS", result="success", user_id=user.id,
                username=user.username, ip=ip)
    return user


def change_password(db: Session, *, user_id: int, old_password: str, new_password: str, ip: str) -> None:
    """桩实现：用户存在时直接覆盖哈希。"""
    user = get_user(db, user_id)
    if user is None:
        raise AuthError("USER_NOT_FOUND")
    user.password_hash = hash_password(new_password)
    user.updated_at = utcnow()
    db.commit()
    write_audit(db, "PASSWORD_CHANGED", result="success", user_id=user_id,
                username=user.username, ip=ip)


def get_user(db: Session, user_id: int) -> User | None:
    return db.get(User, user_id)


def to_public_dict(user: User) -> dict:
    """返回公开用户信息，绝不含 password_hash。"""
    return {
        "id": user.id,
        "username": user.username,
        "email": user.email,
        "display_name": user.display_name or user.username,
        "role": user.role,
    }


def seed_demo_users(db: Session) -> None:
    """按 config.DEMO_USERS 幂等创建演示账号。"""
    for item in config.DEMO_USERS:
        exists = db.query(User).filter(User.username == item["username"]).first()
        if exists is not None:
            continue
        db.add(
            User(
                username=item["username"],
                email=item["email"],
                password_hash=hash_password(item["password"]),
                display_name=item["username"],
                role=item["role"],
                is_active=True,
                failed_attempts=0,
            )
        )
    db.commit()


# ---------------------------------------------------------------------------
# 桩路由（供 idp/main.py 在 M2 尚未交付时回退使用）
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
            config.CSRF_COOKIE,
            token,
            httponly=True,
            samesite="lax",
            path="/",
        )
    return response


def _service_query(service: str) -> str:
    return f"?service={quote(service, safe='')}" if service else ""


@router.get("/register")
def register_page(
    request: Request,
    service: str | None = None,
    db: Session = Depends(get_db),
):
    token, need_set = _csrf_token_for(request)
    response = render(
        request,
        "register.html",
        {
            "service": service or "",
            "csrf_token": token,
            "error": None,
            "values": {},
            "login_url": "/login" + _service_query(service or ""),
        },
    )
    return _attach_csrf(response, token, need_set)


@router.post("/register")
def register_submit(
    request: Request,
    username: str = Form(...),
    email: str = Form(...),
    password: str = Form(...),
    confirm_password: str = Form(...),
    csrf_token: str = Form(""),
    service: str = Form(""),
    db: Session = Depends(get_db),
):
    from sso_common.stubs import protocol_stub, session_stub

    ip = _client_ip(request)
    values = {"username": username, "email": email}
    try:
        from sso_common.stubs.protocol_stub import enforce_csrf

        enforce_csrf(request, csrf_token)
    except CSRFError:
        token, need_set = _csrf_token_for(request)
        response = render(
            request,
            "register.html",
            {
                "service": service,
                "csrf_token": token,
                "error": "CSRF 校验失败，请刷新页面重试",
                "values": values,
                "login_url": "/login" + _service_query(service),
            },
            status_code=403,
        )
        return _attach_csrf(response, token, need_set)

    try:
        if service:
            service = protocol_stub.normalize_service(service)
    except TicketError:
        write_audit(db, "SERVICE_REJECTED", result="failure", service=service, ip=ip)
        return render(
            request,
            "error.html",
            {"code": "INVALID_SERVICE", "message": "非法的服务地址", "back_url": None},
            status_code=400,
        )

    token, need_set = _csrf_token_for(request)
    if password != confirm_password:
        response = render(
            request,
            "register.html",
            {
                "service": service,
                "csrf_token": token,
                "error": "两次输入的密码不一致",
                "values": values,
                "login_url": "/login" + _service_query(service),
            },
            status_code=400,
        )
        return _attach_csrf(response, token, need_set)

    try:
        user = register_user(db, username=username, email=email, password=password, ip=ip)
    except AuthError as exc:
        response = render(
            request,
            "register.html",
            {
                "service": service,
                "csrf_token": token,
                "error": exc.message,
                "values": values,
                "login_url": "/login" + _service_query(service),
            },
            status_code=400,
        )
        return _attach_csrf(response, token, need_set)

    raw_tgc, _tgc = session_stub.create_tgc_session(
        db,
        user_id=user.id,
        ip=ip,
        user_agent=request.headers.get("user-agent", "")[:255],
    )
    if service:
        ticket = protocol_stub.issue_service_ticket(
            db, tgc_session_id=_tgc.id, user_id=user.id, service=service
        )
        location = session_stub.build_callback_url(service, ticket)
    else:
        location = "/portal"
    response = RedirectResponse(location, status_code=302)
    response.set_cookie(
        config.TGC_COOKIE, raw_tgc, max_age=config.TGC_TTL,
        httponly=True, samesite="lax", path="/",
    )
    return response


@router.post("/api/password")
def change_password_submit(
    request: Request,
    old_password: str = Form(""),
    new_password: str = Form(""),
    confirm_password: str = Form(""),
    csrf_token: str = Form(""),
    db: Session = Depends(get_db),
):
    from sso_common.stubs import session_stub
    from sso_common.stubs.protocol_stub import enforce_csrf

    ip = _client_ip(request)
    tgc = session_stub.resolve_tgc(db, request.cookies.get(config.TGC_COOKIE))
    if tgc is None:
        raise SessionError("UNAUTHENTICATED")
    try:
        enforce_csrf(request, csrf_token)
    except CSRFError:
        raise
    try:
        if new_password != confirm_password:
            raise AuthError("WEAK_PASSWORD", "两次输入的密码不一致")
        change_password(
            db, user_id=tgc.user_id, old_password=old_password,
            new_password=new_password, ip=ip,
        )
    except AuthError as exc:
        user = get_user(db, tgc.user_id) or _stub_alice(db)
        token, need_set = _csrf_token_for(request)
        sessions = session_stub.list_user_sessions(db, user_id=tgc.user_id)
        response = render(
            request,
            "portal.html",
            {
                "user": to_public_dict(user),
                "tgc_sessions": sessions["tgc"],
                "app_sessions": sessions["apps"],
                "csrf_token": token,
                "msg": None,
                "error": exc.message,
                "apps": config.APPS,
                "password_changed": False,
            },
            status_code=400,
        )
        return _attach_csrf(response, token, need_set)
    return RedirectResponse("/portal?msg=password_changed", status_code=302)
