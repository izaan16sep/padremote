"""M1 acceptance test: draws a circle on the PC screen through the real UDP path.

Authenticates over TCP with the PIN, then sends MOVE packets at a fixed rate using
absolute deadlines (no drifting delay). The cursor should trace a smooth circle.

    python tools/udp_test.py --legacy --host 192.168.1.20 --pin 123456

This diagnostic intentionally exercises only the insecure v1 compatibility mode.
"""

from __future__ import annotations

import argparse
import ctypes
import json
import math
import socket
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from padserver import config, protocol  # noqa: E402


def handshake(host: str, port: int, pin: str) -> dict:
    tcp = socket.create_connection((host, port), timeout=config.HELLO_TIMEOUT_S)
    tcp.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
    tcp.settimeout(config.HELLO_TIMEOUT_S)

    hello = {
        "t": "hello",
        "proto": config.LEGACY_PROTO_VERSION,
        "pin": pin,
        "device": "udp_test.py",
    }
    tcp.sendall(json.dumps(hello).encode() + b"\n")

    message = _read_line(tcp)
    if message.get("t") == "denied":
        tcp.close()
        raise SystemExit(f"server denied the handshake: {message.get('reason')}")
    if message.get("t") != "welcome":
        tcp.close()
        raise SystemExit(f"unexpected reply to hello: {message}")

    return {"tcp": tcp, "session": int(message["session"]), "udp_port": int(message["udp_port"])}


def _read_line(sock: socket.socket) -> dict:
    buffer = b""
    while b"\n" not in buffer:
        chunk = sock.recv(4096)
        if not chunk:
            raise SystemExit("server closed the connection during the handshake")
        buffer += chunk
    return json.loads(buffer.split(b"\n", 1)[0])


def keepalive(tcp: socket.socket) -> None:
    """Drain anything the server sent and reply with a ping (2 s heartbeat)."""
    tcp.setblocking(False)
    try:
        while True:
            if not tcp.recv(8192):
                break
    except (BlockingIOError, OSError):
        pass
    finally:
        tcp.setblocking(True)
    tcp.sendall(b'{"t":"ping"}\n')


def draw_circle(udp: socket.socket, session: int, tcp: socket.socket, args) -> None:
    ticks = max(1, int(round(args.hz * args.seconds)))
    period = 1.0 / args.hz
    step = (2.0 * math.pi * args.revolutions) / ticks

    buffer = bytearray(protocol.LEGACY_PACKET_SIZE)
    seq = 0
    sent = 0
    sent_x = 0
    sent_y = 0
    started = time.perf_counter()
    next_at = started
    next_ping = started + config.HEARTBEAT_S
    next_report = started + 1.0

    for tick in range(1, ticks + 1):
        angle = step * tick
        x = int(round(args.radius * math.cos(angle)))
        y = int(round(args.radius * math.sin(angle)))
        dx = x - sent_x
        dy = y - sent_y
        sent_x, sent_y = x, y

        if dx or dy:
            protocol.encode_move_into(
                buffer, seq, session, dx, dy, version=config.LEGACY_PROTO_VERSION
            )
            udp.send(buffer)
            seq = (seq + 1) & 0xFFFF
            sent += 1

        now = time.perf_counter()
        if now >= next_ping:
            keepalive(tcp)
            next_ping = now + config.HEARTBEAT_S
        if now >= next_report:
            elapsed = now - started
            print(f"  {elapsed:5.1f}s  {sent:5d} packets  {sent / elapsed:6.1f} pkt/s", flush=True)
            next_report = now + 1.0

        next_at += period
        wait = next_at - time.perf_counter()
        if wait > 0:
            if wait > config.TEST_SPIN_S:
                time.sleep(wait - config.TEST_SPIN_S)
            while time.perf_counter() < next_at:
                pass

    elapsed = time.perf_counter() - started
    print(f"  done: {sent} MOVE packets in {elapsed:.2f}s = {sent / elapsed:.1f} pkt/s")
    print("  the cursor circles once per revolution around where it started;")
    print("  check the server console for loss and jitter")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Send a circle of MOVE packets to padserver")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=config.TCP_PORT)
    parser.add_argument("--pin", required=True)
    parser.add_argument(
        "--legacy",
        action="store_true",
        help="allow this diagnostic to use insecure protocol v1",
    )
    parser.add_argument("--hz", type=float, default=config.TEST_SEND_HZ)
    parser.add_argument("--seconds", type=float, default=config.TEST_SECONDS)
    parser.add_argument("--radius", type=int, default=config.TEST_RADIUS_PX)
    parser.add_argument("--revolutions", type=float, default=config.TEST_REVOLUTIONS)
    args = parser.parse_args(argv)
    if not args.legacy:
        parser.error("this diagnostic uses v1; pass --legacy and start padserver with --legacy")

    if sys.platform == "win32":
        ctypes.WinDLL("winmm").timeBeginPeriod(1)

    print(f"connecting to {args.host}:{args.port} ...")
    connection = handshake(args.host, args.port, args.pin)
    session = connection["session"]
    tcp = connection["tcp"]
    print(f"paired, session {session:08x}, udp port {connection['udp_port']}")

    udp = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    udp.setsockopt(socket.IPPROTO_IP, socket.IP_TOS, 0x10)
    udp.connect((args.host, connection["udp_port"]))

    try:
        draw_circle(udp, session, tcp, args)
    finally:
        udp.close()
        tcp.close()
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except KeyboardInterrupt:
        print("\ninterrupted")
