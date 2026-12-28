# -*- coding: utf-8 -*-
"""Shared PostgreSQL connection pool defaults.

Used by all 14 engine ``handlers/config.py`` modules so connection pool and
schema fallback defaults stay identical across engines.
"""

from __future__ import annotations

__all__ = [
    "DEFAULT_DB_BACKEND",
    "DEFAULT_DB_SCHEMA",
    "DB_POOL_DEFAULT_SIZE",
    "DB_POOL_MIN_SIZE",
    "DB_POOL_MAX_IDLE_SECONDS",
    "DB_POOL_TIMEOUT_SECONDS",
]

DEFAULT_DB_BACKEND = "dynamodb"
DEFAULT_DB_SCHEMA = "silvaengine"
DB_POOL_DEFAULT_SIZE = 10
DB_POOL_MIN_SIZE = 2
DB_POOL_MAX_IDLE_SECONDS = 300
DB_POOL_TIMEOUT_SECONDS = 60
