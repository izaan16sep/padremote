"""Loopback-only JSON-lines API for PadStudio and the Island."""

from __future__ import annotations

import asyncio
import hashlib
import hmac
import json
import logging
import secrets
from pathlib import Path
from typing import Awaitable, Callable

from . import config

log = logging.getLogger(__name__)

JsonHandler = Callable[[dict], Awaitable[dict] | dict]


def ensure_token(path: Path = config.STUDIO_TOKEN_PATH) -> str:
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        token = path.read_text(encoding="utf-8").strip()
        if token:
            return token
    token = secrets.token_urlsafe(32)
    path.write_text(token, encoding="utf-8")
    return token


class LocalIpc:
    def __init__(self, handler: JsonHandler, port: int = config.STUDIO_IPC_PORT,
                 token_path: Path = config.STUDIO_TOKEN_PATH) -> None:
        self.handler = handler
        self.port = port
        self.bound_port = port
        self.token_path = token_path
        self.token: str | None = None
        self.server: asyncio.AbstractServer | None = None

    async def start(self) -> bool:
        try:
            self.token = ensure_token(self.token_path)
            self.server = await asyncio.start_server(
                self._handle, "127.0.0.1", self.port,
            )
            if self.server.sockets:
                self.bound_port = self.server.sockets[0].getsockname()[1]
            log.info("Studio loopback IPC listening on 127.0.0.1:%d", self.port)
            return True
        except OSError as exc:
            log.warning("Studio loopback IPC unavailable: %s", exc)
            return False

    async def close(self) -> None:
        if self.server is not None:
            self.server.close()
            await self.server.wait_closed()
            self.server = None

    async def _handle(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        try:
            raw = await asyncio.wait_for(reader.readline(), 5.0)
            if not raw or len(raw) > 64_000:
                return
            request = json.loads(raw)
            if not isinstance(request, dict):
                return
            supplied = request.pop("token", "")
            if (
                self.token is None
                or not isinstance(supplied, str)
                or not hmac.compare_digest(supplied, self.token)
            ):
                await self._send(writer, {"ok": False, "error": "unauthorized"})
                return
            result = self.handler(request)
            if asyncio.iscoroutine(result):
                result = await result
            if not isinstance(result, dict):
                result = {"ok": False, "error": "invalid response"}
            await self._send(writer, result)
        except (asyncio.TimeoutError, json.JSONDecodeError, OSError, ValueError):
            return
        finally:
            writer.close()
            try:
                await writer.wait_closed()
            except OSError:
                pass

    @staticmethod
    async def _send(writer: asyncio.StreamWriter, response: dict) -> None:
        writer.write(json.dumps(response, separators=(",", ":")).encode("utf-8") + b"\n")
        await writer.drain()
