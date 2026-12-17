# AGENTS.md · 项目协作与 AI 工作规范

本文件面向参与本项目的 AI 编程助手与开发者，约束必须遵守的契约与工作方式。

## 项目定位

- **1 个认证中心（IdP）+ 2 个业务应用（SP）**，自研票据式单点登录，含单点登出。
- 交付物：**代码 + 文档**（不做 PPT）。
- 核心原则：**契约先行、模块独立、一次性集成**。
- 完整方案见任务书《单点登录系统实现方案（七人独立分工版）》§2、§3、§4。

## 硬约束（不得违反）

1. **域名与端口**：`sso.test:8000`（IdP）、`app1.test:8001`（应用 A）、`app2.test:8002`（应用 B）。不得用 `127.0.0.1:端口` 替代域名。
2. **只改自己所有权范围内的路径**：
   - M1：`sso_common/**`、`idp/main.py`、`run_all.py`、`requirements.txt`、`hosts.sample`、README 骨架、`.gitignore`、占位模板；
   - M2：`idp/auth/**`；M3：`idp/protocol/**`；M4：`idp/session/**`；
   - M5：`apps/sso_client/**`、`apps/app_a/**`、`apps/app_b/**`；
   - M6：`idp/templates/**`、`idp/static/**`、`apps/templates/**`、`apps/static/**`；
   - M7：`tests/**`、`docs/**`、README 终稿。
3. **冻结契约不得改动**：路径、字段名、表结构、函数签名、错误码、Cookie 名、模板文件名与变量名一律以任务书 §3 为准。发现缺口先提给 M1，不擅自修改。
4. **依赖白名单**：仅允许 `requirements.txt` 中的 8 个固定版本依赖；不引入前端框架、构建工具或 CDN。
5. **安全红线**：
   - 用户身份只能通过 back-channel `/serviceValidate` 获取；
   - ST 一次性、60s 过期、绑定 service；
   - service 必须白名单校验；所有 POST 必须校验 CSRF；
   - 密码只存 Argon2 哈希；DB 不存 ST/TGC 原文；
   - 日志不得出现密码、票据原文、TGC 原文（只允许哈希前 8 位）；
   - Cookie 一律 `HttpOnly` + `SameSite=Lax`。
6. **代码规范**：Python 3.11+、同步 `def` 路由、类型注解、公共函数中文 docstring、`logging` 记录、异常统一用 `sso_common.errors`。
7. **Git**：每人独立分支 `feat/mN-*`，不直接推送 `main`；只提交自己所有权范围内的文件；`data/`、`__pycache__/`、`.env` 不提交。

## 常用命令

```bash
# 安装依赖（uv 已配置阿里云镜像；pip 也请使用镜像）
uv sync
# 或
pip install -r requirements.txt -i https://mirrors.aliyun.com/pypi/simple/

# 全量启动（需先配置 hosts）
python run_all.py
# 或
uv run python run_all.py

# 仅启动 IdP（未交付模块自动回退到桩）
python -m idp.main
# 强制桩模式
SSO_USE_STUBS=1 python -m idp.main

# 测试（M7 交付后）
pytest -q
pytest -m e2e -q   # 需真实 hosts 与三个服务
```

## 运行环境要点

- 安装依赖优先使用镜像源：
  - pip：`-i https://mirrors.aliyun.com/pypi/simple/`
  - uv：`pyproject.toml` 中已配置默认索引 `https://mirrors.aliyun.com/pypi/simple/`
- hosts 配置见根目录 `hosts.sample`：
  ```
  127.0.0.1 sso.test
  127.0.0.1 app1.test
  127.0.0.1 app2.test
  ```
- 环境变量：
  - `SSO_USE_STUBS=1`：强制 IdP 使用桩实现；
  - `SSO_IDP_STUB=1`：应用 SDK 跳过真实 IdP（M5 使用）；
  - `SSO_DB_URL`、`SSO_HMAC_SECRET`、`SSO_SECRET_APP_A`、`SSO_SECRET_APP_B`：覆盖默认配置。

## 公共库使用速查（`sso_common/`）

- 常量：`from sso_common import config`
- 异常：`from sso_common.errors import SSOError, AuthError, TicketError, SessionError, CSRFError`
- 模型：`from sso_common.models import User, TgcSession, ServiceTicket, AppSession, AuditLog, utcnow`
- 数据库：`from sso_common.db import get_db, init_db, SessionLocal, engine`
- 安全：`gen_token` / `sha256_hex` / `hmac_sign` / `hmac_verify` / `hash_password` / `verify_password` / `make_csrf_token` / `verify_csrf_token` / `sign_notify_body` / `verify_notify_body`
- 审计：`write_audit(db, event_type, *, result, ...)`
- HTTP：`request_json(method, url, *, params, json, headers, timeout)`
- 应用组装：`create_app(title, routers, templates_dir, static_dir=None)`、`render(request, template, context, status_code=200)`

## 完成工作后的要求

1. 对照对应模块任务书的“验收标准”逐条自检并输出证据；
2. 契约未覆盖的情况先说明假设，不擅自修改契约；
3. 自查 `git status`，只提交自己所有权范围内的文件；
4. 认为工作值得保存时提交到自己的分支并推送。
