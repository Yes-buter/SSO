"""FastAPI 应用组装工具（§3.3 冻结契约）。

create_app 统一负责：
- init_db()
- 挂载 Jinja2Templates 到 app.state.templates
- 挂载静态目录（存在时）
- /healthz
- SSOError 统一响应（HTML 渲染 error.html / JSON 返回 {"error": code}）
- 所有响应加 Cache-Control: no-store
- 请求日志（只记录路径，不记录查询串，避免泄露 ticket）
"""
from __future__ import annotations

import logging
import os

from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from sso_common.db import init_db
from sso_common.errors import SSOError

logger = logging.getLogger("sso_common.devkit")


def _wants_json(request: Request) -> bool:
    path = request.url.path
    if path.startswith("/api/") or path == "/serviceValidate":
        return True
    accept = request.headers.get("accept", "")
    if "application/json" in accept and "text/html" not in accept:
        return True
    return False


def create_app(
    title: str,
    routers: list,
    templates_dir: str,
    static_dir: str | None = None,
) -> FastAPI:
    """创建并配置 FastAPI 应用。

    :param title: 应用标题
    :param routers: 待挂载的 APIRouter 列表
    :param templates_dir: Jinja2 模板目录
    :param static_dir: 静态资源目录；目录不存在时跳过挂载
    """
    init_db()

    app = FastAPI(title=title, docs_url=None, redoc_url=None, openapi_url=None)
    templates = Jinja2Templates(directory=templates_dir)
    app.state.templates = templates

    if static_dir and os.path.isdir(static_dir):
        app.mount("/static", StaticFiles(directory=static_dir), name="static")

    for router in routers:
        if router is not None:
            app.include_router(router)

    @app.get("/healthz")
    def healthz() -> dict:
        return {"ok": True}

    @app.exception_handler(SSOError)
    async def sso_error_handler(request: Request, exc: SSOError):
        if _wants_json(request):
            return JSONResponse(
                {"error": exc.code},
                status_code=exc.http_status,
            )
        response = render(
            request,
            "error.html",
            {"code": exc.code, "message": exc.message, "back_url": None},
            status_code=exc.http_status,
        )
        return response

    @app.middleware("http")
    async def no_store_and_log(request: Request, call_next):
        response = await call_next(request)
        response.headers["Cache-Control"] = "no-store"
        logger.info("%s %s -> %s", request.method, request.url.path, response.status_code)
        return response

    return app


def render(
    request: Request,
    template: str,
    context: dict,
    status_code: int = 200,
) -> HTMLResponse:
    """按契约从 ``request.app.state.templates`` 渲染模板。"""
    templates: Jinja2Templates = request.app.state.templates
    return templates.TemplateResponse(
        request=request,
        name=template,
        context=context,
        status_code=status_code,
    )
