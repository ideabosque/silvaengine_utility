# -*- coding: utf-8 -*-
"""Shared Redis email verification code implementation.

``user_engine`` and ``merchant_engine`` share the same Redis key and payload
format (``email_code:{purpose}:{email}``), so the store logic lives here.
Each engine supplies only its settings lookup and Redis client factory via
subclass hooks.
"""

from __future__ import annotations

import json
import logging
import secrets
from typing import Any, Dict

from .email_code_defaults import (
    EMAIL_CODE_DEFAULT_LENGTH,
    EMAIL_CODE_DEFAULT_MAX_VERIFY_ATTEMPTS,
    EMAIL_CODE_DEFAULT_PASSWORD_RESET_TTL_SECONDS,
    EMAIL_CODE_DEFAULT_RATE_LIMIT_SECONDS,
    EMAIL_CODE_DEFAULT_TTL_SECONDS,
)

logger = logging.getLogger(__name__)

#: Redis key prefix for verification codes.
KEY_PREFIX = "email_code"
#: Redis key prefix for failed verification attempt counters.
ATTEMPTS_PREFIX = "email_code_attempts"
#: Redis socket connect/read timeout in seconds.
REDIS_SOCKET_TIMEOUT_SECONDS = 10


def _build_key(purpose: str, email: str) -> str:
    """Build the Redis key for a verification code."""
    return f"{KEY_PREFIX}:{purpose}:{email}"


def _build_attempts_key(purpose: str, email: str) -> str:
    """Build the Redis key for a verification attempt counter."""
    return f"{ATTEMPTS_PREFIX}:{purpose}:{email}"


def generate_code() -> str:
    """Generate a fixed-length numeric verification code (default 6 digits)."""
    return str(secrets.randbelow(10 ** EMAIL_CODE_DEFAULT_LENGTH)).zfill(
        EMAIL_CODE_DEFAULT_LENGTH
    )


def create_redis_client(cfg: Dict[str, Any]) -> Any:
    """Create a Redis client from ``settings["email_code_redis"]``."""
    # 铁律三 fast-fail：不再回退 localhost:6379 默认连接，配置缺失即抛错
    # （静默兜底会把验证码写错实例）。
    host = cfg.get("host")
    if not host:
        raise ValueError(
            "Redis 连接配置缺失: email_code_redis.host（存储铁律三：配置仅经 context 注入，"
            "禁止 localhost 默认兜底）"
        )
    port = cfg.get("port")
    if not port:
        raise ValueError(
            "Redis 连接配置缺失: email_code_redis.port（存储铁律三：配置仅经 context 注入，"
            "禁止 6379 默认兜底）"
        )
    username = cfg.get("username")
    password = cfg.get("password")
    db = int(cfg.get("db", 0))

    import redis

    return redis.Redis(
        host=host,
        port=int(port),
        username=username,
        password=password,
        db=db,
        decode_responses=True,
        socket_connect_timeout=REDIS_SOCKET_TIMEOUT_SECONDS,
        socket_timeout=REDIS_SOCKET_TIMEOUT_SECONDS,
    )


class EmailCodeRepositoryBase:
    """Shared verification code repository.

    Subclasses provide ``_get_config()`` and ``_get_redis_client()``.
    """

    @classmethod
    def _get_config(cls) -> Dict[str, Any]:
        raise NotImplementedError

    @classmethod
    def _get_redis_client(cls) -> Any:
        raise NotImplementedError

    @classmethod
    def _get_ttl(cls, purpose: str) -> int:
        """Return TTL in seconds for the given verification purpose."""
        cfg = cls._get_config()
        if purpose == "PASSWORD_RESET":
            return int(
                cfg.get(
                    "password_reset_ttl_seconds",
                    EMAIL_CODE_DEFAULT_PASSWORD_RESET_TTL_SECONDS,
                )
            )
        return int(cfg.get("code_ttl_seconds", EMAIL_CODE_DEFAULT_TTL_SECONDS))

    @classmethod
    def check_rate_limit(cls, purpose: str, email: str) -> bool:
        """Return True when sending is allowed (not in cooldown)."""
        client = cls._get_redis_client()
        key = _build_key(purpose, email)
        ttl = client.ttl(key)
        cfg = cls._get_config()
        rate_limit = int(
            cfg.get("rate_limit_seconds", EMAIL_CODE_DEFAULT_RATE_LIMIT_SECONDS)
        )
        code_ttl = cls._get_ttl(purpose)
        if ttl > (code_ttl - rate_limit):
            return False
        return True

    @classmethod
    def store_code(cls, purpose: str, email: str, code: str) -> None:
        """Store a verification code in Redis with its TTL."""
        client = cls._get_redis_client()
        key = _build_key(purpose, email)
        ttl = cls._get_ttl(purpose)
        data = json.dumps({"code": code, "used": False})
        client.set(key, data, ex=ttl)
        client.delete(_build_attempts_key(purpose, email))

    @classmethod
    def verify_code(cls, purpose: str, email: str, code: str) -> Dict[str, Any]:
        """Verify and consume a verification code."""
        client = cls._get_redis_client()
        key = _build_key(purpose, email)
        attempts_key = _build_attempts_key(purpose, email)
        cfg = cls._get_config()
        max_attempts = int(
            cfg.get(
                "max_verify_attempts",
                EMAIL_CODE_DEFAULT_MAX_VERIFY_ATTEMPTS,
            )
        )

        raw = client.get(key)
        if raw is None:
            return {"valid": False, "reason": "not_found", "remaining_attempts": 0}

        try:
            data = json.loads(raw)
        except (json.JSONDecodeError, TypeError):
            return {"valid": False, "reason": "not_found", "remaining_attempts": 0}

        stored_code = data.get("code")
        is_used = data.get("used", False)
        if is_used:
            return {"valid": False, "reason": "used", "remaining_attempts": 0}

        if stored_code != code:
            attempts = client.incr(attempts_key)
            client.expire(attempts_key, cls._get_ttl(purpose))
            remaining = max_attempts - attempts
            if attempts >= max_attempts:
                client.delete(key)
                client.delete(attempts_key)
                return {
                    "valid": False,
                    "reason": "attempts_exceeded",
                    "remaining_attempts": 0,
                }
            return {
                "valid": False,
                "reason": "mismatch",
                "remaining_attempts": remaining,
            }

        data["used"] = True
        remaining_ttl = client.ttl(key)
        if remaining_ttl and remaining_ttl > 0:
            client.set(key, json.dumps(data), ex=remaining_ttl)
        else:
            client.set(key, json.dumps(data), ex=60)
        client.delete(attempts_key)
        return {"valid": True, "reason": "ok", "remaining_attempts": 0}

    @classmethod
    def delete_code(cls, purpose: str, email: str) -> None:
        """Delete a verification code and its attempt counter."""
        client = cls._get_redis_client()
        client.delete(_build_key(purpose, email))
        client.delete(_build_attempts_key(purpose, email))

    @classmethod
    def peek_code(cls, purpose: str, email: str, code: str) -> Dict[str, Any]:
        """Verify a code without consuming it (for pre-check flows)."""
        client = cls._get_redis_client()
        key = _build_key(purpose, email)
        attempts_key = _build_attempts_key(purpose, email)
        cfg = cls._get_config()
        max_attempts = int(
            cfg.get(
                "max_verify_attempts",
                EMAIL_CODE_DEFAULT_MAX_VERIFY_ATTEMPTS,
            )
        )

        raw = client.get(key)
        if raw is None:
            return {"valid": False, "reason": "not_found"}

        try:
            data = json.loads(raw)
        except (json.JSONDecodeError, TypeError):
            return {"valid": False, "reason": "not_found"}

        if data.get("used", False):
            return {"valid": False, "reason": "used"}

        if data.get("code") != code:
            attempts = client.incr(attempts_key)
            client.expire(attempts_key, cls._get_ttl(purpose))
            if attempts >= max_attempts:
                client.delete(key)
                client.delete(attempts_key)
                return {"valid": False, "reason": "attempts_exceeded"}
            return {"valid": False, "reason": "mismatch"}

        return {"valid": True, "reason": "ok"}
