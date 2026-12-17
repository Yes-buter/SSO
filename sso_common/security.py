"""安全原语（§3.3 冻结契约）：随机 token、哈希、HMAC、CSRF、密码哈希。

所有密码只使用 Argon2；票据/TGC 在库中只存 SHA-256；签名比较使用常量时间。
"""
from __future__ import annotations

import hashlib
import hmac as _hmac
import secrets

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError

from sso_common import config

_ph = PasswordHasher()

_SHA256_PREFIX = "sha256="


def gen_token(nbytes: int = 32) -> str:
    """生成 URL 安全的随机 token。"""
    return secrets.token_urlsafe(nbytes)


def sha256_hex(raw: str) -> str:
    """返回字符串的 64 位十六进制 SHA-256 摘要。"""
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def _hmac_hex_bytes(secret: str, payload: bytes) -> str:
    return _hmac.new(secret.encode("utf-8"), payload, hashlib.sha256).hexdigest()


def hmac_sign(secret: str, payload: str) -> str:
    """对字符串 payload 计算 HMAC-SHA256，返回十六进制字符串。"""
    return _hmac_hex_bytes(secret, payload.encode("utf-8"))


def hmac_verify(secret: str, payload: str, sig: str) -> bool:
    """常量时间校验 HMAC-SHA256 签名。"""
    if not isinstance(sig, str):
        return False
    expected = hmac_sign(secret, payload)
    return _hmac.compare_digest(expected, sig)


def hash_password(password: str) -> str:
    """使用 Argon2 计算密码哈希。"""
    return _ph.hash(password)


def verify_password(password: str, stored: str) -> bool:
    """校验明文密码与 Argon2 哈希是否匹配；任何校验异常均视为不匹配。"""
    if not password or not stored:
        return False
    try:
        return _ph.verify(stored, password)
    except (VerifyMismatchError, VerificationError, InvalidHashError):
        return False


def make_csrf_token() -> str:
    """生成 CSRF Token，格式为 ``<rand>.<hmac>``，使用 ``HMAC_SECRET`` 签名。"""
    rand = gen_token(16)
    sig = hmac_sign(config.HMAC_SECRET, rand)
    return f"{rand}.{sig}"


def verify_csrf_token(token: str) -> bool:
    """仅校验 CSRF Token 的签名是否有效。"""
    if not isinstance(token, str):
        return False
    parts = token.split(".", 1)
    if len(parts) != 2 or not parts[0] or not parts[1]:
        return False
    rand, sig = parts
    return hmac_verify(config.HMAC_SECRET, rand, sig)


def sign_notify_body(service: str, body: bytes) -> str:
    """为登出通知 body 生成签名头值 ``sha256=<hex>``，密钥按 service 取。"""
    secret = config.SERVICE_SECRETS.get(service)
    if secret is None:
        raise ValueError(f"未知 service，无法获取签名密钥: {service}")
    digest = _hmac_hex_bytes(secret, body)
    return f"{_SHA256_PREFIX}{digest}"


def verify_notify_body(service: str, body: bytes, header: str) -> bool:
    """校验登出通知签名头；service 未知或格式错误一律返回 False。"""
    if not isinstance(header, str) or not header.startswith(_SHA256_PREFIX):
        return False
    secret = config.SERVICE_SECRETS.get(service)
    if secret is None:
        return False
    expected = _hmac_hex_bytes(secret, body)
    provided = header[len(_SHA256_PREFIX):]
    return _hmac.compare_digest(expected, provided)
