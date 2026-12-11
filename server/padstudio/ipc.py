from __future__ import annotations

import json
import socket
from pathlib import Path


class IpcClient:
    def __init__(self, host: str = "127.0.0.1", port: int = 48652,
                 token_path: Path | None = None) -> None:
        self.host = host
        self.port = port
        self.token_path = token_path

    def request(self, message: dict, timeout: float = 2.0) -> dict:
        token = ""
        if self.token_path is not None:
            token = self.token_path.read_text(encoding="utf-8").strip()
        payload = dict(message)
        payload["token"] = token
        with socket.create_connection((self.host, self.port), timeout=timeout) as sock:
            sock.sendall(json.dumps(payload, separators=(",", ":")).encode("utf-8") + b"\n")
            data = b""
            while not data.endswith(b"\n"):
                chunk = sock.recv(65536)
                if not chunk:
                    break
                data += chunk
        if not data:
            return {"ok": False, "error": "no response"}
        result = json.loads(data)
        return result if isinstance(result, dict) else {"ok": False, "error": "invalid response"}
