"""PIN pairing (Section 4.3). Tokens, QR window and the tray icon arrive in M7."""

from __future__ import annotations

import secrets

from . import config


def new_pin() -> str:
    value = secrets.randbelow(10 ** config.PIN_DIGITS)
    return str(value).zfill(config.PIN_DIGITS)


def check_pin(expected: str, given: object) -> bool:
    if not isinstance(given, str):
        return False
    return secrets.compare_digest(expected.encode(), given.strip().encode())
