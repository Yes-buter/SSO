"""统一异常与错误码（§3.3 冻结契约）。

业务代码一律抛出本模块中的异常类型，不自行定义异常类。
"""
from __future__ import annotations

_ERROR_MESSAGES: dict[str, str] = {
    # AuthError
    "USER_EXISTS": "用户名已被占用",
    "EMAIL_EXISTS": "邮箱已被注册",
    "WEAK_PASSWORD": "密码不符合口令策略",
    "INVALID_CREDENTIALS": "用户名或密码错误",
    "ACCOUNT_LOCKED": "账号已被锁定，请稍后再试",
    "ACCOUNT_DISABLED": "账号已被停用",
    "USER_NOT_FOUND": "用户不存在",
    "WRONG_OLD_PASSWORD": "原密码不正确",
    # TicketError
    "INVALID_SERVICE": "非法的服务地址",
    "INVALID_TICKET": "票据无效",
    "TICKET_EXPIRED": "票据已过期",
    "TICKET_CONSUMED": "票据已被使用",
    "SERVICE_MISMATCH": "票据与服务不匹配",
    # SessionError
    "SESSION_NOT_FOUND": "会话不存在",
    "UNAUTHENTICATED": "未登录",
    "FORBIDDEN": "无权操作",
    # CSRFError
    "CSRF_INVALID": "CSRF 校验失败，请刷新页面重试",
    # 限流
    "RATE_LIMITED": "请求过于频繁，请稍后再试",
}

_ERROR_STATUS: dict[str, int] = {
    "USER_EXISTS": 400,
    "EMAIL_EXISTS": 400,
    "WEAK_PASSWORD": 400,
    "INVALID_CREDENTIALS": 401,
    "ACCOUNT_LOCKED": 401,
    "ACCOUNT_DISABLED": 401,
    "USER_NOT_FOUND": 404,
    "WRONG_OLD_PASSWORD": 400,
    "INVALID_SERVICE": 400,
    "INVALID_TICKET": 400,
    "TICKET_EXPIRED": 400,
    "TICKET_CONSUMED": 400,
    "SERVICE_MISMATCH": 400,
    "SESSION_NOT_FOUND": 404,
    "UNAUTHENTICATED": 401,
    "FORBIDDEN": 403,
    "CSRF_INVALID": 403,
    "RATE_LIMITED": 429,
}


class SSOError(Exception):
    """所有业务异常的基类。

    :param code: 错误码（大写蛇形，见 §3.3 / §3.7）
    :param message: 可直接展示的中文文案；缺省按错误码取默认文案
    :param http_status: HTTP 状态码；缺省按错误码取默认值
    """

    def __init__(
        self,
        code: str,
        message: str | None = None,
        http_status: int | None = None,
    ) -> None:
        self.code: str = code
        self.message: str = message if message is not None else _ERROR_MESSAGES.get(code, code)
        self.http_status: int = (
            http_status if http_status is not None else _ERROR_STATUS.get(code, 400)
        )
        super().__init__(f"{self.code}: {self.message}")


class AuthError(SSOError):
    """认证与账号相关错误。"""


class TicketError(SSOError):
    """票据与服务校验相关错误。"""


class SessionError(SSOError):
    """会话相关错误。"""


class CSRFError(SSOError):
    """CSRF 校验失败。"""
