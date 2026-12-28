# -*- coding: utf-8 -*-
"""Shared email verification code defaults (user_engine + merchant_engine).

``user_engine`` and ``merchant_engine`` share the same Redis key and payload
format (``email_code:{purpose}:{email}``), so their fallback defaults must
stay identical. Keep the single source here and override via
``settings["email_code_redis"]`` at runtime.
"""

from __future__ import annotations

__all__ = [
    "EMAIL_CODE_DEFAULT_TTL_SECONDS",
    "EMAIL_CODE_DEFAULT_RATE_LIMIT_SECONDS",
    "EMAIL_CODE_DEFAULT_MAX_VERIFY_ATTEMPTS",
    "EMAIL_CODE_DEFAULT_LENGTH",
    "EMAIL_CODE_DEFAULT_PASSWORD_RESET_TTL_SECONDS",
]

#: Verification code TTL in seconds (default 10 minutes).
EMAIL_CODE_DEFAULT_TTL_SECONDS = 600
#: Minimum resend interval in seconds.
EMAIL_CODE_DEFAULT_RATE_LIMIT_SECONDS = 60
#: Maximum verification attempts before deleting the code.
EMAIL_CODE_DEFAULT_MAX_VERIFY_ATTEMPTS = 5
#: Numeric verification code length.
EMAIL_CODE_DEFAULT_LENGTH = 6
#: Password reset code TTL in seconds (default 15 minutes).
EMAIL_CODE_DEFAULT_PASSWORD_RESET_TTL_SECONDS = 900
