"""PIN pairing, one-time tokens and QR payloads (Section 4.3, M7).

The PIN is printed by the console and shown in the tray's QR window. It stays valid for
the lifetime of the server process so `python -m padserver` keeps working exactly as it
did before M7 (a new PIN every run). A successful PIN hello issues a random 32-byte
token; only a salted hash of each token is written to %APPDATA%\\PadRemote\\tokens.json,
so the file alone cannot be used to log in.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import logging
import os
import secrets
import threading
import time
import urllib.parse
from dataclasses import dataclass
from pathlib import Path

from . import config

log = logging.getLogger(__name__)


def new_pin() -> str:
    value = secrets.randbelow(10 ** config.PIN_DIGITS)
    return str(value).zfill(config.PIN_DIGITS)


def check_pin(expected: str, given: object) -> bool:
    if not isinstance(given, str):
        return False
    return secrets.compare_digest(expected.encode(), given.strip().encode())


def _hash_token(salt_hex: str, token: str) -> str:
    salt = bytes.fromhex(salt_hex)
    return hmac.new(salt, token.encode("utf-8"), hashlib.sha256).hexdigest()


class TokenStore:
    """Paired phones: a salted SHA-256 hash per token, never the token itself.

    `path=None` keeps the store in memory, which is what tests use. A real server passes
    `config.TOKENS_PATH`; the file is written atomically and survives a restart.
    """

    def __init__(self, path: Path | None = None) -> None:
        self.path = path
        self._lock = threading.Lock()
        self._entries: list[dict] = []
        self._load()

    # --- public API ---
    def issue(self, name: str, protocol_version: int = config.PROTO_VERSION) -> str:
        """Create a new 32-byte token, remember its hash, return the token once."""
        token = secrets.token_bytes(config.TOKEN_BYTES).hex()
        entry = {
            "id": secrets.token_hex(8),
            "name": _clean_name(name),
            "salt": secrets.token_bytes(config.TOKEN_SALT_BYTES).hex(),
            "protocol": protocol_version,
        }
        entry["hash"] = _hash_token(entry["salt"], token)
        with self._lock:
            self._entries.append(entry)
            self._save()
        log.info("paired a new phone (%s)", entry["name"])
        return token

    def verify(self, token: object, protocol_version: int | None = None) -> str | None:
        """Return the paired device name for this token, or None if unknown/revoked."""
        if not isinstance(token, str) or not token:
            return None
        with self._lock:
            entries = list(self._entries)
        for entry in entries:
            if protocol_version is not None and entry.get("protocol") != protocol_version:
                continue
            salt = entry.get("salt")
            stored = entry.get("hash")
            if not isinstance(salt, str) or not isinstance(stored, str):
                continue
            if hmac.compare_digest(stored, _hash_token(salt, token)):
                return str(entry.get("name") or "phone")
        return None

    def forget_all(self) -> int:
        with self._lock:
            count = len(self._entries)
            self._entries = []
            self._save()
        log.info("forgot %d paired phone(s)", count)
        return count

    def count(self) -> int:
        with self._lock:
            return len(self._entries)

    # --- disk ---
    def _load(self) -> None:
        if self.path is None:
            return
        try:
            raw = self.path.read_text(encoding="utf-8")
            data = json.loads(raw)
        except (OSError, ValueError):
            return
        if not isinstance(data, dict) or data.get("version") != 2:
            return
        tokens = data.get("tokens")
        if not isinstance(tokens, list):
            return
        self._entries = [
            entry for entry in tokens
            if isinstance(entry, dict)
            and isinstance(entry.get("salt"), str)
            and isinstance(entry.get("hash"), str)
        ]

    def _save(self) -> None:
        if self.path is None:
            return
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            payload = {"version": 2, "tokens": self._entries}
            temp = self.path.with_name(self.path.name + ".tmp")
            temp.write_text(json.dumps(payload, indent=2), encoding="utf-8")
            os.replace(temp, self.path)
        except OSError as exc:
            # Losing the file must not lose a just-paired session: keep the memory copy.
            log.warning("could not write %s: %s", self.path, exc)


def _clean_name(name: object) -> str:
    text = str(name or "phone").strip()
    return (text[:64] or "phone")


@dataclass(frozen=True)
class PairingInfo:
    """Everything the phone needs from the tray QR code."""

    host: str
    port: int
    pin: str
    name: str
    fingerprint: str | None = None

    def uri(self) -> str:
        values = {"host": self.host, "port": self.port, "pin": self.pin, "name": self.name}
        if self.fingerprint:
            values["fp"] = self.fingerprint
        query = urllib.parse.urlencode(values)
        return f"{config.PAIR_SCHEME}://pair?{query}"


class PairingSession:
    """The PIN and token store shared by the control server, the tray and the QR window."""

    def __init__(
        self,
        pin: str,
        tokens: TokenStore | None = None,
        certificate_fingerprint: str | None = None,
    ) -> None:
        self.pin = pin
        self.tokens = tokens if tokens is not None else TokenStore()
        self.certificate_fingerprint = certificate_fingerprint
        self._pair_window_open = False
        self._pair_window_until = 0.0
        self._wrong_tries = 0
        self._locked_until = 0.0
        self._lock_level = 0
        self._lock = threading.Lock()

    def open_pair_window(self) -> None:
        with self._lock:
            self._pair_window_open = True
            self._pair_window_until = time.monotonic() + config.PAIR_WINDOW_S

    def close_pair_window(self) -> None:
        with self._lock:
            self._pair_window_open = False
            self._pair_window_until = 0.0

    def pair_window_open(self) -> bool:
        now = time.monotonic()
        with self._lock:
            if now >= self._pair_window_until:
                self._pair_window_open = False
            return self._pair_window_open

    def check_pin(self, given: object) -> bool:
        now = time.monotonic()
        with self._lock:
            if now < self._locked_until:
                return False
            if not self._pair_window_open or now >= self._pair_window_until:
                self._pair_window_open = False
                return False
            if not check_pin(self.pin, given):
                self._wrong_tries += 1
                if self._wrong_tries >= config.PIN_MAX_TRIES:
                    duration = config.PIN_LOCK_S * (2 ** self._lock_level)
                    self._lock_level += 1
                    self._locked_until = now + duration
                    self._wrong_tries = 0
                return False
            self._wrong_tries = 0
            return True

    def issue_token(
        self, device: object, protocol_version: int = config.PROTO_VERSION
    ) -> str:
        token = self.tokens.issue(_clean_name(device), protocol_version)
        self.pin = new_pin()
        self.close_pair_window()
        return token

    def verify_token(
        self, token: object, protocol_version: int | None = None
    ) -> str | None:
        return self.tokens.verify(token, protocol_version)
