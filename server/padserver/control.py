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
import ipaddress
import json
import logging
import secrets
import socket
import time
from concurrent.futures import ThreadPoolExecutor

from . import apps, config, inject, media, pairing, power
from .stats import StatsProvider

log = logging.getLogger(__name__)

_LAN_NETWORKS = tuple(ipaddress.ip_network(cidr) for cidr in config.LAN_NETWORKS)


class _Conn:
    __slots__ = (
        "writer", "ip", "session", "last_rx", "background", "stats_task",
        "media_task", "apps_task", "now_subscribed", "issued_token",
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
        self.host = host
        self.tcp_port = tcp_port
        self.udp_port = udp_port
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

    async def start(self) -> None:
        self._loop = asyncio.get_running_loop()
        self._server = await asyncio.start_server(self._handle, self.host, self.tcp_port)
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
            conn.last_rx = time.monotonic()
            self._replace_current(conn)
            self.udp.set_peer(conn.session, ip)
            connected = True
            welcome = {
                "t": "welcome",
                "session": conn.session,
                "pc": config.PC_NAME,
                "udp_port": self.udp_port,
            }
            # M7: the token is shown once, only after a successful PIN pairing.
            if conn.issued_token is not None:
                welcome["token"] = conn.issued_token
            await conn.send(welcome)
            await conn.send({"t": "apps", "apps": await asyncio.to_thread(self.app_catalog.list_apps)})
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
        if message.get("proto") != config.PROTO_VERSION:
            return f"proto {message.get('proto')!r} not supported"

        token = message.get("token")
        if isinstance(token, str) and token:
            if self.pairing.verify_token(token) is None:
                return "This phone is not paired with this PC. Pair it again with the PIN."
            return ""

        if not self.pairing.check_pin(message.get("pin")):
            return "wrong PIN"
        conn.issued_token = self.pairing.issue_token(message.get("device"))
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
            else:
                log.debug("ignoring %r: not part of the current protocol", kind)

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
