"""Entry point: starts the UDP hot path, the TCP control channel and the debug printer."""

from __future__ import annotations

import argparse
import asyncio
import atexit
import logging
import signal
import socket
import sys
import threading

from logging.handlers import RotatingFileHandler

from . import config, control, inject, mouse_settings, pairing, performance, udp_receiver
from .stats import StatsProvider

log = logging.getLogger("padserver")


def setup_logging(to_file: bool = True) -> None:
    handlers: list[logging.Handler] = [logging.StreamHandler(sys.stdout)]
    if to_file:
        config.DATA_DIR.mkdir(parents=True, exist_ok=True)
        handlers.append(
            RotatingFileHandler(
                config.LOG_PATH,
                maxBytes=config.LOG_MAX_BYTES,
                backupCount=config.LOG_BACKUPS,
                encoding="utf-8",
            )
        )
    logging.basicConfig(
        level=logging.DEBUG,
        format="%(asctime)s %(levelname)-7s %(name)s: %(message)s",
        handlers=handlers,
    )
    logging.getLogger("asyncio").setLevel(logging.WARNING)


def start_debug_printer(receiver: udp_receiver.UdpReceiver, stop: threading.Event) -> None:
    """Once a second: packets/s, loss, out-of-order, jitter p50/p99 (Section 8)."""

    def loop() -> None:
        last_packets = 0
        last_sends = 0
        while not stop.wait(config.DEBUG_INTERVAL_S):
            stats = receiver.stats
            expected, lost = receiver.loss()
            p50, p99 = stats.jitter_percentiles()
            per_s = stats.received - last_packets
            sends_s = stats.send_calls - last_sends
            last_packets, last_sends = stats.received, stats.send_calls
            loss_pct = (lost / expected * 100.0) if expected else 0.0
            print(
                f"[1s] {per_s:4d} pkt/s  sends {sends_s:4d}  "
                f"loss {lost}/{expected} ({loss_pct:.1f}%)  ooo {stats.stale}  "
                f"jitter p50 {p50:5.1f} ms p99 {p99:5.1f} ms  "
                f"rejected {stats.rejected}  inject failed {stats.inject_failed}",
                flush=True,
            )

    threading.Thread(target=loop, name="debug-stats", daemon=True).start()


def local_ipv4_addresses() -> list[str]:
    """Private IPv4 addresses of this PC: what the phone types in (M2 manual pairing)."""
    found: list[str] = []

    # A UDP connect() only picks the outgoing interface; it sends no packet.
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as probe:
            probe.connect(("192.0.2.1", 9))
            found.append(probe.getsockname()[0])
    except OSError:
        pass

    try:
        for info in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET):
            found.append(info[4][0])
    except OSError:
        pass

    unique: list[str] = []
    for ip in found:
        if control.is_private_lan(ip) and ip not in unique:
            unique.append(ip)
    return unique


def format_lan_ips(addresses: list[str]) -> str:
    return ", ".join(addresses) if addresses else "none found - run ipconfig"


def print_banner(
    pin: str,
    dry_run: bool,
    tcp_port: int,
    udp_port: int,
    pointer: str,
    lan_ips: list[str],
    performance_lines: list[str],
) -> None:
    mode = (
        "DRY RUN (no SendInput, no Windows changes)"
        if dry_run
        else "live SendInput"
    )
    print()
    print("  PadRemote server")
    print("  " + "-" * 46)
    print(f"  PC name   : {config.PC_NAME}")
    print(f"  LAN IP    : {format_lan_ips(lan_ips)}")
    print(f"  TCP       : {tcp_port}")
    print(f"  UDP       : {udp_port}")
    print(f"  PIN       : {pin}")
    print(f"  Injection : {mode}")
    print(f"  Pointer   : {pointer}")
    print("  Performance:")
    for line in performance_lines:
        print(f"    {line}")
    print("  " + "-" * 46)
    print("  On the phone: tap the status pill, type the LAN IP and the PIN.")
    print("  Test tool : python tools/udp_test.py --host 127.0.0.1 --pin " + pin)
    if dry_run:
        print("  Dry run: no SendInput and no Windows setting is changed.")
    else:
        print("  These Windows settings are restored when the server stops.")
    print(flush=True)


def configure_pointer(dry_run: bool) -> str:
    """Apply the automatic pointer settings unless this is a dry run (change C-04).

    A dry run must leave Windows exactly as it is, so it calls neither apply() nor
    restore() and registers no exit handler that could write a setting.
    """
    if dry_run:
        return "not touched (--dry-run)"

    atexit.register(mouse_settings.restore)
    install_stop_handlers()
    if mouse_settings.apply():
        return f"Enhance off, speed {config.MOUSE_SPEED_TARGET} (restored on exit)"
    if not config.MOUSE_AUTOFIX:
        return "left alone (MOUSE_AUTOFIX is off)"
    return "could not be changed, see the log"


def configure_performance(dry_run: bool) -> list[performance.Step]:
    """Apply C-14 unless this is a dry run; return one banner line per step.

    Like C-04, a dry run changes nothing and registers no exit handler. A normal run
    still repairs anything a crashed previous run left behind, even with autofix off.
    """
    if dry_run:
        return [
            performance.Step(
                "PC performance",
                performance.SKIPPED,
                "--dry-run: no Windows setting is changed",
            )
        ]

    atexit.register(performance.restore)
    performance.recover()
    return performance.apply()


def install_stop_handlers() -> None:
    """Restore the pointer settings on Ctrl+C, Ctrl+Break and SIGTERM, then exit.

    SIGBREAK is Windows' deliverable equivalent of SIGTERM: a process started in its own
    console group (or a console close handler) can only be stopped gracefully that way.
    """

    def handler(signum, frame):  # noqa: ARG001 - signal signature is fixed
        mouse_settings.restore()
        performance.restore()
        raise SystemExit(128 + signum)

    for name in ("SIGINT", "SIGBREAK", "SIGTERM"):
        sig = getattr(signal, name, None)
        if sig is None:
            continue
        try:
            signal.signal(sig, handler)
        except (ValueError, OSError):
            log.debug("could not install a %s handler", name)


def run_forever(server: control.ControlServer) -> None:
    async def main() -> None:
        await server.start()
        try:
            await asyncio.Event().wait()
        except asyncio.CancelledError:
            pass
        finally:
            await server.close()

    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print("\nstopping")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="padserver", description="PadRemote PC companion")
    parser.add_argument("--debug", action="store_true", help="print packet stats once a second")
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="parse packets but never move the cursor or change Windows settings",
    )
    parser.add_argument("--pin", help="use this PIN instead of a random one (testing)")
    parser.add_argument("--host", default="0.0.0.0")
    parser.add_argument("--tcp-port", type=int, default=config.TCP_PORT)
    parser.add_argument("--udp-port", type=int, default=config.UDP_PORT)
    parser.add_argument("--no-log-file", action="store_true")
    args = parser.parse_args(argv)

    setup_logging(not args.no_log_file)

    if sys.platform != "win32":
        print("padserver needs Windows 10/11 (assumption A1)", file=sys.stderr)
        return 2

    pin = args.pin or pairing.new_pin()
    if not args.dry_run:
        inject.init()
        # M4: a previous hard kill may have left a button down; release once at startup.
        inject.release_all()

    pointer = configure_pointer(args.dry_run)
    performance_lines = [step.line() for step in configure_performance(args.dry_run)]

    print_banner(
        pin,
        args.dry_run,
        args.tcp_port,
        args.udp_port,
        pointer,
        local_ipv4_addresses(),
        performance_lines,
    )

    # M6: optional packages. A missing one never stops the server; say what it affects.
    stats_provider = StatsProvider()
    for note in stats_provider.describe_support():
        print(f"  Note: {note}")
    if stats_provider.describe_support():
        print(flush=True)

    receiver = udp_receiver.UdpReceiver(port=args.udp_port, host=args.host, dry_run=args.dry_run)
    receiver.start()

    server = control.ControlServer(
        udp=receiver,
        pin=pin,
        host=args.host,
        tcp_port=args.tcp_port,
        udp_port=args.udp_port,
        dry_run=args.dry_run,
        stats=stats_provider,
    )

    stop = threading.Event()
    if args.debug:
        start_debug_printer(receiver, stop)

    try:
        run_forever(server)
    finally:
        stop.set()
        receiver.stop()
        receiver.join(timeout=1.0)
        inject.shutdown()
        if not args.dry_run:
            # C-04/C-14: a dry run never writes a Windows setting, restore included.
            mouse_settings.restore()
            performance.restore()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
