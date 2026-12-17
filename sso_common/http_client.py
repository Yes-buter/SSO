"""极简 JSON HTTP 客户端（§3.3 冻结契约）。"""
from __future__ import annotations

from typing import Any

import httpx


def request_json(
    method: str,
    url: str,
    *,
    params: dict | None = None,
    json: dict | None = None,
    headers: dict | None = None,
    timeout: float = 5.0,
) -> tuple[int, dict | str]:
    """发送 HTTP 请求并解析响应。

    :return: ``(status_code, parsed_body)``；能解析为 JSON 时返回对象，否则返回文本。
    :raises httpx.HTTPError: 网络错误或超时由调用方决定如何处理。
    """
    response = httpx.request(
        method,
        url,
        params=params,
        json=json,
        headers=headers,
        timeout=timeout,
    )
    try:
        parsed: Any = response.json()
    except ValueError:
        parsed = response.text
    return response.status_code, parsed
