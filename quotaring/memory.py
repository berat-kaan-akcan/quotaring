"""Keep the C allocator from holding on to freed memory (glibc only; does nothing elsewhere).

glibc gives every worker thread its own heap and seldom returns freed memory to the system, which
a tray app that runs all day never gets back.
"""

from __future__ import annotations

import ctypes
import sys
import time

M_ARENA_MAX = -8  # malloc.h
TRIM_INTERVAL = 60.0
_last_trim = 0.0


def _libc():
    """The C library when it is glibc, else None."""
    if not sys.platform.startswith("linux"):
        return None
    try:
        libc = ctypes.CDLL(None)
        return libc if hasattr(libc, "malloc_trim") and hasattr(libc, "mallopt") else None
    except OSError:
        return None


def share_one_heap() -> bool:
    """One heap for all threads. Call before any thread starts."""
    libc = _libc()
    return libc is not None and libc.mallopt(M_ARENA_MAX, 1) == 1


def release_unused(now: float | None = None) -> bool:
    """Return freed memory to the system, at most once a minute. True when it was attempted."""
    global _last_trim
    now = time.monotonic() if now is None else now
    if _last_trim and now - _last_trim < TRIM_INTERVAL:
        return False
    libc = _libc()
    if libc is None:
        return False
    _last_trim = now
    libc.malloc_trim(0)
    return True
