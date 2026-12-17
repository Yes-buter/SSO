"""全局配置常量（§3.1 冻结契约）。

所有模块必须从本模块读取常量，不得在业务代码中硬编码域名、端口、Cookie 名或时效。
允许通过环境变量覆盖的项已在此处显式声明。
"""
from __future__ import annotations

import os

# ---- 基础地址 ----
IDP_BASE = "http://sso.test:8000"
APP_A_BASE = "http://app1.test:8001"
APP_B_BASE = "http://app2.test:8002"
APPS = [
    {"name": "应用 A", "url": APP_A_BASE},
    {"name": "应用 B", "url": APP_B_BASE},
]

# ---- service 白名单（唯一合法取值，去尾斜杠后精确匹配）----
SERVICE_WHITELIST = {APP_A_BASE, APP_B_BASE}

# ---- 固定路径 ----
CALLBACK_PATH = "/sso/callback"
LOGOUT_NOTIFY_PATH = "/sso/logout-notify"

# ---- Cookie 名 ----
TGC_COOKIE = "SSO_TGC"
CSRF_COOKIE = "SSO_CSRF"
APP_SID_COOKIE = "APP_SID"

# ---- 时效（秒）----
TGC_TTL = 8 * 3600          # 全局会话绝对过期
TGC_IDLE_TTL = 2 * 3600     # 全局会话空闲过期
ST_TTL = 60                 # 服务票据有效期
APP_SESSION_TTL = 8 * 3600  # 应用局部会话有效期

# ---- 认证策略 ----
LOGIN_MAX_FAILS = 5         # 连续失败次数上限
LOGIN_LOCK_SECONDS = 900    # 锁定时长
PASSWORD_MIN_LEN = 10
PASSWORD_RULES = [
    "长度至少 10 位",
    "至少包含大写字母",
    "至少包含小写字母",
    "至少包含数字",
    "至少包含特殊字符",
]

# ---- 限流（次数, 窗口秒）----
RATE_LIMIT_LOGIN = (10, 60)
RATE_LIMIT_DEFAULT = (120, 60)

# ---- 密钥（可用环境变量覆盖）----
HMAC_SECRET = os.getenv("SSO_HMAC_SECRET", "dev-only-hmac-secret-change-me")
SERVICE_SECRETS = {         # back-channel 登出通知的签名密钥，按 service 区分
    APP_A_BASE: os.getenv("SSO_SECRET_APP_A", "dev-secret-app-a"),
    APP_B_BASE: os.getenv("SSO_SECRET_APP_B", "dev-secret-app-b"),
}

# ---- 数据库 ----
DB_URL = os.getenv("SSO_DB_URL", "sqlite:///./data/sso.db")

# ---- 演示账号（M2 启动时 seed）----
DEMO_USERS = [
    {"username": "alice", "email": "alice@example.com", "password": "Alice@123456", "role": "user"},
    {"username": "admin", "email": "admin@example.com", "password": "Admin@123456", "role": "admin"},
]
