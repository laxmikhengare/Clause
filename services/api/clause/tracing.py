"""Langfuse tracing (§6). On from day one, but a no-op when keys aren't configured, so nothing
breaks in dev or CI without secrets."""

from __future__ import annotations

import logging
from contextlib import contextmanager
from functools import lru_cache

from clause.config import get_settings

logger = logging.getLogger(__name__)


@lru_cache
def get_langfuse():
    s = get_settings()
    if not s.langfuse_enabled:
        return None
    try:
        from langfuse import Langfuse

        return Langfuse(
            public_key=s.langfuse_public_key,
            secret_key=s.langfuse_secret_key,
            host=s.langfuse_host,
        )
    except Exception as e:  # noqa: BLE001
        logger.warning("Langfuse init failed (%s); tracing disabled", e)
        return None


@contextmanager
def trace(name: str, **metadata):
    """Lightweight span. Yields the Langfuse trace object, or None when disabled."""
    client = get_langfuse()
    if client is None:
        yield None
        return
    t = client.trace(name=name, metadata=metadata)
    try:
        yield t
    finally:
        try:
            client.flush()
        except Exception:  # noqa: BLE001
            pass
