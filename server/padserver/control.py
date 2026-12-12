"""TCP control channel (Section 4.2): newline-delimited JSON, one object per message.

M1 implements hello/welcome/denied plus the 2 s ping / 6 s timeout heartbeat that keeps
UDP admission open. C-13 adds the phone's `bg` / `fg` messages: after `bg` the heartbeat
uses the long BG_TIMEOUT_S so a locked phone is not dropped. M4 adds the `btn` message
(l/r/m, down/up) and M5 the `key` and `text` messages. M6 adds `sub` (stats once a
second, only while the PC tab is visible) and `power`. M7 authenticates with a token
from an earlier PIN pairing (or a PIN again as a fallback) and issues a new token in
`welcome`. M8 media polling and controls run on a dedicated worker.
M9 sends the PC-owned app list and dispatches app IDs through its catalog.
"""

from __future__ import annotations

import asyncio
import base64
import ipaddress
import json
import logging
import re
import secrets
import socket
import ssl
import time
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor

from . import apps, config, inject, media, pairing, power
from .network_info import lan_mac_addresses
from .stats import StatsProvider

log = logging.getLogger(__name__)

_LAN_NETWORKS = tuple(ipaddress.ip_network(cidr) for cidr in config.LAN_NETWORKS)


class _Conn:
    __slots__ = (
        "writer", "ip", "session", "last_rx", "background", "stats_task",
        "media_task", "apps_task", "now_subscribed", "issued_token",
        "udp_key",
    )

    def __init__(self, writer: asyncio.StreamWriter, ip: str) -> None:
        self.writer = writer
        self.ip = ip
        self.session = 0
        self.last_rx = time.monotonic()
        # C-13: the phone says bg while it is backgrounded or the screen is off.
        self.background = False
        # M6: the task that sends `stats` while the phone is subscribed.
        self.stats_task: asyncio.Task | None = None
        # M7: a token issued by a PIN hello, sent back once in `welcome`.
        self.issued_token: str | None = None
        self.udp_key: bytes | None = None
        # M8: media updates carry position only while the Now tab is visible.
        self.media_task: asyncio.Task | None = None
        # M9: watch the server-owned app list for edits while a phone is connected.
        self.apps_task: asyncio.Task | None = None
        self.now_subscribed = False

    async def send(self, message: dict) -> None:
        self.writer.write(json.dumps(message, separators=(",", ":")).encode() + b"\n")
        await self.writer.drain()


class ControlServer:
    def __init__(
        self,
        udp,
        pin: str | None = None,
        host: str = "0.0.0.0",
        tcp_port: int = config.TCP_PORT,
        udp_port: int = config.UDP_PORT,
        dry_run: bool = False,
        stats: StatsProvider | None = None,
        pairing_state: pairing.PairingSession | None = None,
        media_provider=None,
        app_catalog=None,
        lan_ips: list[str] | None = None,
        ssl_context: ssl.SSLContext | None = None,
        legacy: bool = False,
    ) -> None:
        self.udp = udp
        self.dry_run = dry_run
        self.stats = stats if stats is not None else StatsProvider()
        self.media_provider = media_provider if media_provider is not None else media.WindowsMediaBackend()
        self.app_catalog = app_catalog if app_catalog is not None else apps.AppCatalog()
        self._media_executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="pad-media")
        self._media_tasks: set[asyncio.Future] = set()
        self._app_tasks: set[asyncio.Task] = set()
        self._power_tasks: set[asyncio.Task] = set()
        self._desk_tasks: set[asyncio.Task] = set()
        self._desk_pending: dict[str, asyncio.Future] = {}
        self._desk_actions: dict[str, dict] = {}
        self._desk_queue: asyncio.Queue[dict] = asyncio.Queue(maxsize=32)
        self._studio_last_seen = 0.0
        self._last_scene_at = 0.0
        self._lan_macs = lan_mac_addresses()
        self.host = host
        self.tcp_port = tcp_port
        self.udp_port = udp_port
        self.legacy = legacy
        self.protocol_version = (
            config.LEGACY_PROTO_VERSION if legacy else config.PROTO_VERSION
        )
        self.ssl_context = ssl_context
        self.lan_ips = list(lan_ips or [])
        self._server: asyncio.AbstractServer | None = None
        self._current: _Conn | None = None
        self._loop: asyncio.AbstractEventLoop | None = None
        self.bound_port = 0
        # M7: the control server, tray and QR window share one PIN/token store.
        self.pairing = pairing_state or pairing.PairingSession(
            pin or pairing.new_pin(), pairing.TokenStore()
        )

    @property
    def pin(self) -> str:
        return self.pairing.pin

    def local_status(self) -> dict:
        conn = self._current
        pairing_active = self.pairing.pair_window_open()
        return {
            "t": "status",
            "ok": True,
            "phone_connected": conn is not None,
            "pc": config.PC_NAME,
            "tcp_port": self.bound_port or self.tcp_port,
            "udp_port": self.udp_port,
            "move_packets": getattr(
                getattr(self.udp, "stats", None), "moves", 0
            ),
            "jitter_p99_ms": (
                self.udp.stats.jitter_percentiles()[1]
                if getattr(self.udp, "stats", None) is not None else 0.0
            ),
            "lan_ips": self.lan_ips,
            "pairing_active": pairing_active,
            **({"pin": self.pin} if pairing_active else {}),
        }

    async def handle_local_request(self, message: dict) -> dict:
        kind = message.get("t")
        if kind == "status":
            return self.local_status()
        if kind == "island_snapshot":
            result = self.local_status()
            snapshot = await asyncio.get_running_loop().run_in_executor(
                self._media_executor, self.media_provider.snapshot
            )
            if snapshot is not None:
                result.update({
                    "track_id": snapshot.track_id,
                    "title": snapshot.title,
                    "artist": snapshot.artist,
                    "source": (
                        snapshot.track_id.split("\0", 1)[0]
                        if snapshot.track_id else ""
                    ),
                })
            return result
        if kind == "ping":
            return {"ok": True, "t": "pong"}
        if kind == "studio_poll":
            self._studio_last_seen = time.monotonic()
            while not self._desk_queue.empty():
                command = self._desk_queue.get_nowait()
                if command["request_id"] in self._desk_pending or command["request_id"].startswith("local-"):
                    return {"ok": True, "t": "desk_command", **command}
            return {"ok": True, "t": "idle"}
        if kind == "studio_result":
            request_id = message.get("request_id")
            future = self._desk_pending.get(request_id) if isinstance(request_id, str) else None
            if future is None or future.done():
                return {"ok": False, "error": "unknown or expired request"}
            result = {
                "ok": message.get("ok") is True,
                "msg": str(message.get("msg", ""))[:256],
            }
            text = message.get("text")
            if isinstance(text, str):
                result["text"] = text[:config.CLIPBOARD_SYNC_MAX_CHARS]
            future.set_result(result)
            return {"ok": True, "t": "result_ack"}
        if kind == "pair_open":
            self.pairing.open_pair_window()
            port = self.bound_port or self.tcp_port
            info = pairing.PairingInfo(
                self.lan_ips[0] if self.lan_ips else "",
                port,
                self.pin,
                config.PC_NAME,
                self.pairing.certificate_fingerprint,
            )
            return {
                "ok": True, "t": "pair_state", "pin": self.pin,
                "host": info.host, "port": info.port, "uri": info.uri(),
            }
        if kind == "pair_close":
            self.pairing.close_pair_window()
            return {"ok": True, "t": "pair_state", "pairing_active": False}
        if kind == "now":
            snapshot = await asyncio.get_running_loop().run_in_executor(
                self._media_executor, self.media_provider.snapshot
            )
            if snapshot is None:
                return {"ok": False, "error": "media status unavailable"}
            result = {
                "ok": True, "t": "now", "title": snapshot.title,
                "artist": snapshot.artist, "status": snapshot.status,
                "pos": snapshot.position_ms, "dur": snapshot.duration_ms,
                "vol": snapshot.volume, "track_id": snapshot.track_id,
                "move_packets": getattr(
                    getattr(self.udp, "stats", None), "moves", 0
                ),
            }
            if snapshot.track_id and message.get("art") is not False:
                result["source"] = snapshot.track_id.split("\0", 1)[0]
                art = await asyncio.get_running_loop().run_in_executor(
                    self._media_executor, self.media_provider.album_art
                )
                if isinstance(art, bytes) and len(art) <= config.MEDIA_ART_MAX_BYTES:
                    result["art"] = base64.b64encode(art).decode("ascii")
            return result
        if kind == "widgets":
            sample = await asyncio.to_thread(self.stats.sample)
            battery = None
            network = None
            psutil_module = getattr(self.stats, "_psutil", None)
            if psutil_module is not None:
                try:
                    value = await asyncio.to_thread(psutil_module.sensors_battery)
                    if value is not None:
                        battery = max(0, min(100, int(round(value.percent))))
                except (AttributeError, OSError, RuntimeError):
                    battery = None
                try:
                    interfaces = await asyncio.to_thread(psutil_module.net_if_stats)
                    network = any(
                        name.lower() not in {"loopback", "lo"} and interface.isup
                        for name, interface in interfaces.items()
                    )
                except (AttributeError, OSError, RuntimeError):
                    network = None
            return {
                "ok": True, "t": "widgets",
                "cpu": sample.get("cpu"),
                "ram": sample.get("ram"),
                "gpu": sample.get("gpu"),
                "battery": battery,
                "network": network,
            }
        if kind == "media":
            if (
                message.get("a") == "mute"
                and isinstance(message.get("v"), bool)
            ):
                set_mute = getattr(self.media_provider, "set_mute", None)
                if not callable(set_mute):
                    return {"ok": False, "t": "media_result"}
                succeeded = await asyncio.get_running_loop().run_in_executor(
                    self._media_executor, set_mute, message["v"]
                )
                return {"ok": bool(succeeded), "t": "media_result"}
            command = parse_media_command(message)
            if command is None:
                return {"ok": False, "error": "invalid media command"}
            action, value = command
            ok = await asyncio.get_running_loop().run_in_executor(
                self._media_executor, self.media_provider.perform, action, value
            )
            return {"ok": bool(ok), "t": "media_result"}
        if kind == "desk":
            action = message.get("a")
            item_id = message.get("id")
            if action not in {"scene"} or not isinstance(item_id, str):
                return {"ok": False, "error": "unsupported local desktop action"}
            request_id = f"local-{secrets.token_hex(8)}"
            self._desk_queue.put_nowait({
                "request_id": request_id,
                "a": action,
                "id": item_id,
            })
            return {"ok": True, "t": "desk_result", "a": action,
                    "request_id": request_id}
        return {"ok": False, "error": "unknown request"}

    async def start(self) -> None:
        self._loop = asyncio.get_running_loop()
        if not self.legacy and self.ssl_context is None:
            raise RuntimeError("TLS is required; provide a server SSL context or use --legacy.")
        self._server = await asyncio.start_server(
            self._handle,
            self.host,
            self.tcp_port,
            ssl=self.ssl_context,
            ssl_handshake_timeout=(
                config.TLS_HANDSHAKE_TIMEOUT_S if self.ssl_context is not None else None
            ),
        )
        if self._server.sockets:
            self.bound_port = self._server.sockets[0].getsockname()[1]
        log.info("TCP listening on %s:%d", self.host, self.bound_port)

    async def close(self) -> None:
        for task in tuple(self._media_tasks):
            task.cancel()
        self._media_tasks.clear()
        for task in tuple(self._app_tasks):
            task.cancel()
        self._app_tasks.clear()
        for task in tuple(self._desk_tasks):
            task.cancel()
        self._desk_tasks.clear()
        for future in self._desk_pending.values():
            if not future.done():
                future.cancel()
        self._desk_pending.clear()
        self._desk_actions.clear()
        if self._current is not None:
            self._stop_stats(self._current)
            self._stop_media(self._current)
            self._stop_apps(self._current)
            self._current.writer.close()
            self._current = None
        if self._server is not None:
            self._server.close()
            await self._server.wait_closed()
            self._server = None
        self.stats.close()
        self._media_executor.shutdown(wait=False, cancel_futures=True)

    # --- M7: tray actions from another thread ---
    def drop_current_threadsafe(self) -> None:
        """Forget all phones also drops the live session, so the phone must pair again."""
        loop = self._loop
        if loop is None or not loop.is_running():
            return
        asyncio.run_coroutine_threadsafe(self._drop_current(), loop)

    async def _drop_current(self) -> None:
        conn = self._current
        if conn is None:
            return
        self._current = None
        self._stop_stats(conn)
        self._stop_media(conn)
        self._stop_apps(conn)
        inject.release_all()
        self.udp.clear_peer(conn.session)
        _quiet_close(conn.writer)
        log.info("session %08x closed by the tray", conn.session)

    # --- connection lifecycle ---
    async def _handle(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        ip = _peer_ip(writer)
        conn = _Conn(writer, ip)
        beat: asyncio.Task | None = None
        connected = False
        try:
            _set_nodelay(writer)
            if not is_lan_peer(ip):
                await conn.send(_denied("peer is not on a private network"))
                log.warning("refused control connection from public address %s", ip)
                return

            reason = await self._handshake(reader, conn)
            if reason is None:
                log.info("%s hung up before hello", ip)
                return
            if reason:
                await conn.send(_denied(reason))
                log.info("denied %s: %s", ip, reason)
                return

            conn.session = self._new_session()
            if not self.legacy:
                conn.udp_key = secrets.token_bytes(config.UDP_KEY_BYTES)
            conn.last_rx = time.monotonic()
            self._replace_current(conn)
            self.udp.set_peer(
                conn.session,
                ip,
                key=conn.udp_key,
                version=self.protocol_version,
            )
            connected = True
            welcome = {
                "t": "welcome",
                "session": conn.session,
                "pc": config.PC_NAME,
                "udp_port": self.udp_port,
                "proto": self.protocol_version,
            }
            if conn.udp_key is not None:
                welcome["udp_key"] = conn.udp_key.hex()
            welcome["macs"] = self._lan_macs
            # M7: the token is shown once, only after a successful PIN pairing.
            if conn.issued_token is not None:
                welcome["token"] = conn.issued_token
            await conn.send(welcome)
            await conn.send({"t": "apps", "apps": await asyncio.to_thread(self.app_catalog.list_apps)})
            await conn.send(await self._desktop_state())
            log.info("phone %s connected, session %08x", ip, conn.session)

            beat = asyncio.create_task(self._heartbeat(conn))
            conn.media_task = asyncio.create_task(self._media_loop(conn))
            conn.apps_task = asyncio.create_task(self._apps_loop(conn))
            await self._pump(reader, conn)
        except asyncio.TimeoutError:
            log.info("handshake timed out for %s", ip)
        except (ConnectionError, OSError) as exc:
            log.info("connection with %s lost: %s", ip, exc)
        except ValueError:
            log.info("connection with %s sent an over-long line", ip)
        finally:
            if beat is not None:
                beat.cancel()
            self._stop_stats(conn)
            self._stop_media(conn)
            self._stop_apps(conn)
            if connected:
                inject.release_all()
                self.udp.clear_peer(conn.session)
                if self._current is conn:
                    self._current = None
                log.info("phone %s disconnected, session %08x", ip, conn.session)
            _quiet_close(writer)

    async def _handshake(self, reader: asyncio.StreamReader, conn: _Conn) -> str | None:
        """None to close silently, "" on success, otherwise the reason to send in `denied`.

        M7: a `token` from an earlier pairing is used instead of the PIN. A token that is
        wrong or was forgotten is refused with a clear reason so the phone can show the
        pairing screen. A `pin` still works (PIN fallback) and issues a fresh token.
        """
        raw = await asyncio.wait_for(reader.readline(), config.HELLO_TIMEOUT_S)
        if not raw:
            return None
        try:
            message = json.loads(raw)
        except ValueError:
            return "malformed hello"
        if not isinstance(message, dict) or message.get("t") != "hello":
            return "expected hello"
        if message.get("proto") != self.protocol_version:
            return f"proto {message.get('proto')!r} not supported"

        token = message.get("token")
        if isinstance(token, str) and token:
            if self.pairing.verify_token(token, self.protocol_version) is None:
                return "This phone is not paired with this PC. Pair it again with the PIN."
            return ""

        if not self.pairing.check_pin(message.get("pin")):
            return "wrong PIN"
        conn.issued_token = self.pairing.issue_token(
            message.get("device"), self.protocol_version
        )
        return ""

    async def _pump(self, reader: asyncio.StreamReader, conn: _Conn) -> None:
        while True:
            line = await reader.readline()
            if not line:
                return
            conn.last_rx = time.monotonic()
            try:
                message = json.loads(line)
            except ValueError:
                continue
            if not isinstance(message, dict):
                continue

            kind = message.get("t")
            if kind == "ping":
                await conn.send({"t": "pong"})
            elif kind == "pong":
                pass
            elif kind == "bg":
                conn.background = True
                log.debug("phone %s is in the background (session %08x)", conn.ip, conn.session)
            elif kind == "fg":
                conn.background = False
                log.debug("phone %s is in the foreground (session %08x)", conn.ip, conn.session)
            elif kind == "btn":
                # M4: b = l/r/m, s = down/up. inject.button is a no-op in --dry-run and
                # ignores an unknown button, so a bad line cannot crash the session.
                inject.button(str(message.get("b", "")), message.get("s") == "down")
            elif kind == "key":
                handle_key(message)
            elif kind == "text":
                # M5: never log the text itself (Section 8: typed text is never logged).
                inject.text(message.get("s"))
            elif kind == "sub":
                # M6: `stats` true/false. Stats only flow while the PC tab is visible.
                if "stats" in message:
                    self._set_stats(conn, message.get("stats") is True)
                # M8: positions are sent once a second only while Now is visible.
                if "now" in message:
                    conn.now_subscribed = message.get("now") is True
            elif kind == "power":
                self._start_power(message.get("a"))
            elif kind == "media":
                self._start_media_control(message)
            elif kind == "app":
                self._start_app(message)
            elif kind == "desk":
                await self._handle_desk_message(conn, message)
            else:
                log.debug("ignoring %r: not part of the current protocol", kind)

    async def _desktop_state(self) -> dict:
        from padstudio.core.macros import MacroStore
        from padstudio.core.tool_manager import EXECUTABLES
        from padstudio.core.wallpapers import WallpaperLibrary
        from padstudio.winapi.monitors import get_monitors

        tool_catalog_path = (
            Path(__file__).resolve().parent.parent / "padstudio" / "data" / "tools.json"
        )
        config.WALLPAPERS_PATH.mkdir(parents=True, exist_ok=True)
        try:
            catalog = json.loads(tool_catalog_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            catalog = []
        tools = [
            {"id": item["id"], "name": item["name"], "state": "stopped"}
            for item in catalog
            if isinstance(item, dict)
            and item.get("phone") is True
            and isinstance(item.get("id"), str)
            and isinstance(item.get("name"), str)
            and item["id"] in EXECUTABLES
        ] if isinstance(catalog, list) else []
        try:
            monitors = [
                {"id": str(item.id), "name": item.name[:64],
                 "width": item.width, "height": item.height}
                for item in await asyncio.to_thread(get_monitors)
            ]
        except (OSError, RuntimeError) as exc:
            log.info("Monitor helpers unavailable: %s", exc)
            monitors = []

        def provider_list(method_name: str) -> list:
            method = getattr(self.media_provider, method_name, None)
            if not callable(method):
                return []
            try:
                return method()
            except Exception as exc:
                log.info("Desktop %s unavailable: %s", method_name, exc)
                return []

        loop = asyncio.get_running_loop()
        audio_apps = await loop.run_in_executor(
            self._media_executor, provider_list, "audio_apps"
        )
        audio_outputs = await loop.run_in_executor(
            self._media_executor, provider_list, "audio_outputs"
        )
        def read_toggles() -> dict[str, bool]:
            from padstudio.core.settings import SettingsStore
            from padstudio.winapi import native_settings

            values = {
                "dark_mode": False,
                "desktop_icons": True,
                "taskbar_hide": False,
                "wallpaper_pause": False,
                "mute": False,
                "island": True,
            }
            settings = SettingsStore(config.SETTINGS_PATH)
            values["wallpaper_pause"] = settings.get("wallpaper_paused") is True
            values["island"] = settings.get("island_enabled") is True
            try:
                theme = native_settings.read_theme()
                values["dark_mode"] = theme.get("AppsUseLightTheme") == 0
                values["desktop_icons"] = native_settings.read_desktop_icons_visible()
                values["taskbar_hide"] = not native_settings.read_taskbar_visible()
            except (OSError, RuntimeError) as exc:
                log.debug("Could not read all native desktop toggles: %s", exc)
            is_muted = getattr(self.media_provider, "is_muted", None)
            if callable(is_muted):
                try:
                    values["mute"] = is_muted() is True
                except Exception as exc:
                    log.debug("Could not read the PC mute state: %s", exc)
            return values

        toggle_values = await asyncio.to_thread(read_toggles)
        macros = [
            {"id": item["id"], "name": item["name"]}
            for item in MacroStore(config.MACROS_PATH).load()
        ]
        wallpapers = [
            {"id": item.id, "name": item.name}
            for item in WallpaperLibrary(config.WALLPAPERS_PATH).list()
        ]
        return {
            "t": "desk_state",
            "scenes": [
                {"id": "work", "name": "Work", "active": False},
                {"id": "night", "name": "Night", "active": False},
                {"id": "game", "name": "Game", "active": False},
                {"id": "presentation", "name": "Presentation", "active": False},
                {"id": "clean", "name": "Clean", "active": False},
            ],
            "toggles": [
                {"id": "dark_mode", "name": "Dark mode", "value": toggle_values["dark_mode"]},
                {"id": "desktop_icons", "name": "Desktop icons", "value": toggle_values["desktop_icons"]},
                {"id": "taskbar_hide", "name": "Taskbar hidden", "value": toggle_values["taskbar_hide"]},
                {"id": "wallpaper_pause", "name": "Wallpaper paused", "value": toggle_values["wallpaper_pause"]},
                {"id": "mute", "name": "Mute", "value": toggle_values["mute"]},
                {"id": "island", "name": "Island", "value": toggle_values["island"]},
            ],
            "tools": tools,
            "wallpapers": wallpapers,
            "macros": macros,
            "monitors": monitors,
            "audio_apps": audio_apps,
            "audio_outputs": audio_outputs,
        }

    async def _handle_desk_message(self, conn: _Conn, message: dict) -> None:
        action = message.get("a")
        if not config.DESKTOP_CONTROL_ENABLED or self.legacy:
            await conn.send({
                "t": "desk_unavailable",
                "msg": "Desktop controls require the secure protocol-v2 connection",
            })
            return
        if not _valid_desk_message(message):
            await conn.send({
                "t": "desk_result", "a": action, "ok": False,
                "msg": "Unknown or invalid desktop action",
            })
            return
        if action == "scene":
            now = time.monotonic()
            if now - self._last_scene_at < config.DESK_RATE_LIMIT_S:
                await conn.send({
                    "t": "desk_result", "a": action, "ok": False,
                    "msg": "Please wait before applying another scene",
                })
                return
            self._last_scene_at = now

        if action in {"audio_app", "audio_output"}:
            method_name = (
                "set_audio_app_volume" if action == "audio_app"
                else "set_audio_output"
            )
            method = getattr(self.media_provider, method_name, None)
            if not callable(method):
                succeeded = False
            else:
                loop = asyncio.get_running_loop()
                if action == "audio_app":
                    succeeded = await loop.run_in_executor(
                        self._media_executor, method, message["id"], message["v"]
                    )
                else:
                    succeeded = await loop.run_in_executor(
                        self._media_executor, method, message["id"]
                    )
            await conn.send({
                "t": "desk_result", "a": action, "id": message["id"],
                "v": message.get("v"), "ok": bool(succeeded),
                "msg": "Audio setting updated" if succeeded else "Audio setting unavailable",
            })
            if succeeded:
                await conn.send(await self._desktop_state())
            return
        if action == "monitor":
            from padstudio.winapi.monitors import center_cursor

            try:
                succeeded = await asyncio.to_thread(center_cursor, int(message["id"]))
            except (OSError, RuntimeError, ValueError) as exc:
                log.info("Monitor action unavailable: %s", exc)
                succeeded = False
            await conn.send({
                "t": "desk_result", "a": action, "id": message["id"], "ok": succeeded,
                "msg": "Cursor moved to monitor" if succeeded else "Monitor action unavailable",
            })
            return
        if action == "macro":
            from padstudio.core.macros import MacroStore

            macro = next(
                (item for item in MacroStore(config.MACROS_PATH).load()
                 if item["id"] == message["id"]),
                None,
            )
            succeeded = bool(
                macro and inject.key_tap(macro["key"], macro["mods"])
            )
            await conn.send({
                "t": "desk_result", "a": action, "id": message["id"], "ok": succeeded,
                "msg": "Macro sent" if succeeded else "Macro unavailable",
            })
            return
        if action == "thumb":
            from padstudio.core.wallpapers import (
                WallpaperLibrary, jpeg_thumbnail,
            )

            wallpaper = WallpaperLibrary(config.WALLPAPERS_PATH).find(message["id"])
            thumbnail = None
            if wallpaper is not None:
                try:
                    thumbnail = await asyncio.to_thread(
                        jpeg_thumbnail, wallpaper.path, config.DESK_THUMB_MAX_BYTES
                    )
                except OSError:
                    thumbnail = None
            if thumbnail is None:
                await conn.send({
                    "t": "desk_result", "a": action, "ok": False,
                    "msg": "Wallpaper preview unavailable",
                })
            else:
                await conn.send({
                    "t": "desk_thumb", "id": wallpaper.id,
                    "jpg": base64.b64encode(thumbnail).decode("ascii"),
                })
            return
        if action == "clipboard":
            from padstudio.core.settings import SettingsStore
            from padstudio.winapi.clipboard import read_text

            settings = SettingsStore(config.SETTINGS_PATH)
            if settings.get("clipboard_sync_enabled") is not True:
                await conn.send({
                    "t": "desk_result", "a": action, "ok": False,
                    "msg": "Clipboard sync is off in padstudio settings",
                })
                return
            try:
                text = await asyncio.to_thread(
                    read_text, config.CLIPBOARD_SYNC_MAX_CHARS
                )
            except (OSError, RuntimeError, ValueError) as exc:
                log.info("Clipboard sync unavailable: %s", exc)
                text = None
            response = {
                "t": "desk_result", "a": action, "id": message["id"],
                "ok": text is not None,
                "msg": "Clipboard text received" if text is not None
                else "No readable text is on the PC clipboard",
            }
            if text is not None:
                response["text"] = text
            await conn.send(response)
            return
        if time.monotonic() - self._studio_last_seen > 3.0:
            await conn.send({
                "t": "desk_unavailable", "msg": "padstudio is not running",
            })
            return
        if self._desk_queue.full():
            await conn.send({
                "t": "desk_result", "a": action, "ok": False,
                "msg": "padstudio is busy",
            })
            return
        self._queue_desk_command(conn, message)

    async def _heartbeat(self, conn: _Conn) -> None:
        try:
            while True:
                await asyncio.sleep(config.HEARTBEAT_S)
                timeout = config.BG_TIMEOUT_S if conn.background else config.TIMEOUT_S
                if time.monotonic() - conn.last_rx > timeout:
                    log.info("heartbeat timeout, session %08x", conn.session)
                    inject.release_all()
                    conn.writer.close()
                    return
                await conn.send({"t": "ping"})
        except asyncio.CancelledError:
            raise
        except (ConnectionError, OSError):
            return

    def _queue_desk_command(self, conn: _Conn, message: dict) -> None:
        request_id = secrets.token_hex(12)
        future = asyncio.get_running_loop().create_future()
        self._desk_pending[request_id] = future
        details = {"a": message["a"], "id": message["id"]}
        if "v" in message:
            details["v"] = message["v"]
        self._desk_actions[request_id] = details
        command = {
            "request_id": request_id,
            "a": message["a"],
            "id": message["id"],
        }
        if "v" in message:
            command["v"] = message["v"]
        self._desk_queue.put_nowait(command)
        task = asyncio.create_task(self._finish_desk_command(conn, request_id, future))
        self._desk_tasks.add(task)
        task.add_done_callback(self._desk_tasks.discard)

    async def _finish_desk_command(self, conn: _Conn, request_id: str,
                                   future: asyncio.Future) -> None:
        try:
            result = await asyncio.wait_for(future, timeout=15.0)
            if self._current is conn:
                response = {
                    "t": "desk_result",
                    **self._desk_actions.get(request_id, {}),
                    "ok": result.get("ok") is True,
                    "msg": result.get("msg", ""),
                }
                if isinstance(result.get("text"), str):
                    response["text"] = result["text"][:config.CLIPBOARD_SYNC_MAX_CHARS]
                await conn.send(response)
        except asyncio.TimeoutError:
            if self._current is conn:
                await conn.send({
                    "t": "desk_result",
                    **self._desk_actions.get(request_id, {}),
                    "ok": False,
                    "msg": "padstudio did not respond",
                })
        except (ConnectionError, OSError):
            return
        finally:
            self._desk_pending.pop(request_id, None)
            self._desk_actions.pop(request_id, None)

    # --- M6: stats and power ---
    def _set_stats(self, conn: _Conn, wanted: bool) -> None:
        running = conn.stats_task is not None and not conn.stats_task.done()
        if wanted and not running:
            conn.stats_task = asyncio.create_task(self._stats_loop(conn))
        elif not wanted:
            self._stop_stats(conn)

    @staticmethod
    def _stop_stats(conn: _Conn) -> None:
        task, conn.stats_task = conn.stats_task, None
        if task is not None:
            task.cancel()

    async def _stats_loop(self, conn: _Conn) -> None:
        try:
            while True:
                message = await asyncio.to_thread(self.stats.sample)
                await conn.send(message)
                await asyncio.sleep(config.STATS_INTERVAL_S)
        except asyncio.CancelledError:
            raise
        except (ConnectionError, OSError):
            return

    @staticmethod
    def _stop_media(conn: _Conn) -> None:
        task, conn.media_task = conn.media_task, None
        if task is not None:
            task.cancel()

    @staticmethod
    def _stop_apps(conn: _Conn) -> None:
        task, conn.apps_task = conn.apps_task, None
        if task is not None:
            task.cancel()

    async def _apps_loop(self, conn: _Conn) -> None:
        try:
            while True:
                await asyncio.sleep(config.APP_POLL_S)
                changed = await asyncio.to_thread(self.app_catalog.changed_apps)
                if changed is not None:
                    await conn.send({"t": "apps", "apps": changed})
        except asyncio.CancelledError:
            raise
        except (ConnectionError, OSError):
            return
        except Exception:
            log.exception("app list update failed; the control session remains connected")

    def _start_app(self, message: dict) -> None:
        app_id = message.get("id")
        if not isinstance(app_id, str) or not app_id:
            log.warning("refused an invalid app id")
            return
        if self.dry_run:
            log.info("dry-run ignored app launch request for %r", app_id)
            return
        task = asyncio.create_task(asyncio.to_thread(self.app_catalog.launch, app_id))
        self._app_tasks.add(task)
        task.add_done_callback(self._app_tasks.discard)

    async def _media_loop(self, conn: _Conn) -> None:
        publisher = media.MediaPublisher(self.media_provider)
        loop = asyncio.get_running_loop()
        try:
            while True:
                message = await loop.run_in_executor(
                    self._media_executor, publisher.poll, conn.now_subscribed
                )
                if message is not None:
                    await conn.send(message)
                await asyncio.sleep(config.MEDIA_POLL_S)
        except asyncio.CancelledError:
            raise
        except (ConnectionError, OSError):
            return
        except Exception:
            log.exception("media update failed; the control session remains connected")

    def _start_media_control(self, message: dict) -> None:
        if self.dry_run:
            return
        command = parse_media_command(message)
        if command is None:
            log.warning("refused an invalid media command")
            return
        action, value = command
        task = asyncio.ensure_future(
            asyncio.get_running_loop().run_in_executor(
                self._media_executor, self.media_provider.perform, action, value
            )
        )
        self._media_tasks.add(task)
        task.add_done_callback(self._media_tasks.discard)

    def _start_power(self, action: object) -> None:
        """Run a power intent off the event loop, so a slow command never delays pings."""
        task = asyncio.create_task(asyncio.to_thread(power.perform, action, self.dry_run))
        self._power_tasks.add(task)
        task.add_done_callback(self._power_tasks.discard)

    # --- helpers ---
    def _new_session(self) -> int:
        span = config.SESSION_MAX - config.SESSION_MIN + 1
        return config.SESSION_MIN + secrets.randbelow(span)

    def _replace_current(self, conn: _Conn) -> None:
        """A second phone wins: the old session is dropped so nothing is left half-open."""
        old = self._current
        self._current = conn
        if old is not None:
            log.info("session %08x replaced by a new connection", old.session)
            inject.release_all()
            self.udp.clear_peer(old.session)
            _quiet_close(old.writer)


def _valid_desk_message(message: dict) -> bool:
    action = message.get("a")
    item_id = message.get("id")
    if not isinstance(item_id, str):
        return False
    scenes = {"work", "night", "game", "presentation", "clean"}
    toggles = {"dark_mode", "desktop_icons", "taskbar_hide",
               "wallpaper_pause", "mute", "island"}
    if action == "scene":
        return item_id in scenes | {"restore"}
    if action == "toggle":
        return item_id in toggles and isinstance(message.get("v"), bool)
    if action == "tool":
        from padstudio.core.tool_manager import EXECUTABLES

        catalog_path = Path(__file__).resolve().parent.parent / "padstudio" / "data" / "tools.json"
        try:
            catalog = json.loads(catalog_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return False
        allowed = {
            entry["id"] for entry in catalog
            if isinstance(entry, dict)
            and entry.get("phone") is True
            and isinstance(entry.get("id"), str)
            and entry["id"] in EXECUTABLES
        } if isinstance(catalog, list) else set()
        return item_id in allowed and isinstance(message.get("v"), bool)
    if action == "wp":
        return item_id in {"next", "previous"} or bool(
            re.fullmatch(r"[0-9a-f]{16}", item_id)
        )
    if action == "island":
        return item_id in {"show", "hide"}
    if action == "layout":
        return item_id in {
            "save", "restore", "left_half", "right_half", "left_third",
            "center_third", "right_third", "top_left", "top_right",
            "bottom_left", "bottom_right",
        }
    if action == "display":
        return item_id in {"internal", "clone", "extend", "external"}
    if action == "monitor":
        return (
            len(item_id) <= 2 and item_id.isdecimal()
            and 1 <= int(item_id) <= 16
        )
    if action == "macro":
        return bool(re.fullmatch(r"[a-z0-9_-]{1,32}", item_id))
    if action == "audio_app":
        value = message.get("v")
        return (
            len(item_id) <= 10
            and item_id.isdecimal()
            and 0 < int(item_id) <= 0xFFFFFFFF
            and isinstance(value, int)
            and not isinstance(value, bool)
            and 0 <= value <= 100
        )
    if action == "audio_output":
        return bool(re.fullmatch(r"[0-9a-f]{24}", item_id))
    if action == "clipboard":
        return item_id == "read"
    if action == "thumb":
        return bool(re.fullmatch(r"[0-9a-f]{16}", item_id))
    return False


def handle_key(message: dict) -> None:
    """M5 `key` message: k = key name, s = down/up/tap, mods = modifier names.

    Unknown keys and modifier names are ignored by inject, so a bad line is harmless.
    """
    name = message.get("k")
    if not isinstance(name, str) or not name:
        return
    state = message.get("s")
    if state == "tap":
        raw_mods = message.get("mods")
        mods = [m for m in raw_mods if isinstance(m, str)] if isinstance(raw_mods, list) else []
        inject.key_tap(name, mods)
    elif state == "down":
        inject.key(name, True)
    elif state == "up":
        inject.key(name, False)


def parse_media_command(message: dict) -> tuple[str, int | None] | None:
    """Validate the bounded M8 media intents before they reach Windows APIs."""
    if "vol" in message:
        value = message.get("vol")
        if isinstance(value, int) and not isinstance(value, bool) and 0 <= value <= 100:
            return "volume", value
        return None

    action = message.get("a")
    if not isinstance(action, str) or action not in media.MEDIA_ACTIONS:
        return None
    if action == "seek":
        position = message.get("pos")
        if isinstance(position, int) and not isinstance(position, bool) and position >= 0:
            return action, position
        return None
    return action, None


def is_private_lan(ip: str) -> bool:
    """True for IPv4 addresses inside Section 8's private ranges (no loopback)."""
    try:
        address = ipaddress.ip_address(ip)
    except ValueError:
        return False
    if address.version != 4:
        return False
    return any(address in network for network in _LAN_NETWORKS)


def is_lan_peer(ip: str) -> bool:
    """Section 8: 10/8, 172.16/12 and 192.168/16 only.

    Loopback is allowed on top of those so the M1 acceptance test can run on this machine.
    """
    try:
        address = ipaddress.ip_address(ip)
    except ValueError:
        return False
    if address.is_loopback:
        return True
    return is_private_lan(ip)


def _peer_ip(writer: asyncio.StreamWriter) -> str:
    peer = writer.get_extra_info("peername")
    if not peer:
        return ""
    ip = peer[0]
    return ip[7:] if ip.startswith("::ffff:") else ip


def _set_nodelay(writer: asyncio.StreamWriter) -> None:
    sock = writer.get_extra_info("socket")
    if sock is not None:
        try:
            sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        except OSError:
            pass


def _quiet_close(writer: asyncio.StreamWriter) -> None:
    try:
        writer.close()
    except OSError:
        pass


def _denied(reason: str) -> dict:
    return {"t": "denied", "reason": reason}
