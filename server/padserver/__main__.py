"""Entry point: starts the UDP hot path, the TCP control channel and the debug printer."""

from __future__ import annotations

import argparse
import asyncio
import atexit
import logging
import os
import signal
import socket
import ssl
import sys
import threading

from logging.handlers import RotatingFileHandler

from . import (
    config,
    control,
    discovery,
    firewall,
    inject,
    media,
    mouse_settings,
    pairing,
    performance,
    qrwindow,
    localipc,
    tray,
    udp_receiver,
)
from .stats import StatsProvider
from padstudio.core.security import generate_self_signed_certificate
from padstudio.core.settings import SettingsStore

log = logging.getLogger("padserver")


def setup_logging(to_file: bool = True, level: str = "DEBUG") -> None:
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
        level=getattr(logging, level.upper(), logging.DEBUG),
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
    firewall_lines: list[str] | None = None,
    tray_hint: bool = False,
    legacy: bool = False,
    fingerprint: str | None = None,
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
    if legacy:
        print("  Transport : INSECURE legacy protocol v1 (--legacy)")
    else:
        print("  Transport : TLS 1.2+ with pinned certificate (protocol v2)")
        if fingerprint:
            print(f"  TLS SHA-256: {fingerprint}")
    print(f"  PIN       : {pin}")
    print(f"  Injection : {mode}")
    print(f"  Pointer   : {pointer}")
    print("  Performance:")
    for line in performance_lines:
        print(f"    {line}")
    print("  Firewall:")
    for line in firewall_lines or ["not checked"]:
        print(f"    {line}")
    if tray_hint:
        print("  Tray      : right-click the PadRemote icon -> Pair phone for the QR code")
    print("  " + "-" * 46)
    print(
        "  On the phone: tap the status pill and scan the QR code, or type the LAN IP "
        "and the PIN, then enter the TLS fingerprint."
    )
    print(
        "  Legacy test tool: python tools/udp_test.py --legacy --host 127.0.0.1 --pin "
        + pin
    )
    if not legacy:
        print("  Note: the legacy test tool requires restarting padserver with --legacy.")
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


def build_pairing(
    pin: str | None, certificate_fingerprint: str | None = None
) -> pairing.PairingSession:
    """One PIN/token store for the control server, tray and QR window (M7)."""
    return pairing.PairingSession(
        pin or pairing.new_pin(),
        pairing.TokenStore(config.TOKENS_PATH),
        certificate_fingerprint,
    )


def build_tls_context() -> tuple[ssl.SSLContext, str]:
    key_path, cert_path, fingerprint = generate_self_signed_certificate(config.DATA_DIR)
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.minimum_version = ssl.TLSVersion.TLSv1_2
    context.load_cert_chain(certfile=str(cert_path), keyfile=str(key_path))
    return context, fingerprint


def apply_firewall(tcp_port: int, udp_port: int, dry_run: bool) -> list[str]:
    """Add the two inbound rules when allowed; otherwise return the exact commands."""
    try:
        return firewall.ensure_rules(tcp_port, udp_port, dry_run=dry_run)
    except (OSError, ValueError) as exc:
        return [f"could not be checked ({exc}); allow Python on Private networks by hand"]


def start_discovery(
    tcp_port: int,
    lan_ips: list[str],
    dry_run: bool,
    protocol_version: int = config.PROTO_VERSION,
) -> discovery.Discovery | None:
    """Advertise _padremote._tcp; a missing zeroconf is a note, never a failure."""
    if dry_run:
        print("  Discovery : not started (--dry-run)", flush=True)
        return None
    service = discovery.Discovery(
        port=tcp_port, addresses=lan_ips, protocol_version=protocol_version
    )
    notes = service.start()
    for note in notes:
        print(f"  Note: {note}", flush=True)
    if service.started:
        print("  Discovery : advertising _padremote._tcp", flush=True)
    return service if service.started else None


def start_tray(
    session: pairing.PairingSession,
    tcp_port: int,
    lan_ips: list[str],
    firewall_lines: list[str],
    quit_event: threading.Event,
    on_forget=None,
) -> tray.TrayStatus:
    """Start pystray on its own thread. Missing pystray is a note, never a failure."""
    return tray.start(
        session=session,
        tcp_port=tcp_port,
        lan_ips=lan_ips,
        firewall_lines=firewall_lines,
        quit_event=quit_event,
        on_forget=on_forget,
    )


def start_pairing_window(
    session: pairing.PairingSession,
    tcp_port: int,
    lan_ips: list[str],
    firewall_lines: list[str],
) -> qrwindow.WindowStatus:
    """Open the QR window for the same session the control server and tray use."""
    session.open_pair_window()
    info = tray.pairing_info(session, tcp_port, lan_ips)
    status = qrwindow.show_pairing_window(
        info, firewall_lines, on_close=session.close_pair_window
    )
    if not status.started:
        session.close_pair_window()
    return status


def start_island() -> str:
    """Start the optional Island outside the pointer/control thread."""
    try:
        from padstudio.core.runner import Runner
        argv = (
            [sys.executable, "--island"]
            if getattr(sys, "frozen", False)
            else [sys.executable, "-m", "padstudio", "--island"]
        )
        Runner().start(argv)
        return "started"
    except (OSError, ImportError, ValueError) as exc:
        return f"not started ({exc})"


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


def run_forever(
    server: control.ControlServer,
    quit_event: threading.Event | None = None,
    studio_ipc: localipc.LocalIpc | None = None,
) -> None:
    async def main() -> None:
        await server.start()
        ipc_started = bool(studio_ipc and await studio_ipc.start())
        try:
            if quit_event is None:
                await asyncio.Event().wait()
            else:
                # The tray's Quit sets this from another thread. Poll instead of blocking a
                # worker thread, so Ctrl+C still stops the server immediately.
                while not quit_event.is_set():
                    await asyncio.sleep(0.2)
        except asyncio.CancelledError:
            pass
        finally:
            if ipc_started:
                await studio_ipc.close()
            await server.close()

    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print("\nstopping")


def _ensure_streams() -> None:
    """Give pythonw a place to print (M7 "Start with Windows" runs the server windowless).

    Without this every `print` in the banner would raise AttributeError at login, because
    pythonw leaves sys.stdout and sys.stderr as None. The log file still gets everything.
    """
    for name in ("stdout", "stderr"):
        if getattr(sys, name) is None:
            setattr(sys, name, open(os.devnull, "w", encoding="utf-8"))


def main(argv: list[str] | None = None) -> int:
    _ensure_streams()
    parser = argparse.ArgumentParser(prog="padserver", description="PadRemote PC companion")
    parser.add_argument("--debug", action="store_true", help="print packet stats once a second")
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="parse packets but never move the cursor or change Windows settings",
    )
    parser.add_argument("--pin", help="use this PIN instead of a random one (testing)")
    parser.add_argument(
        "--tray",
        action="store_true",
        help="compatibility flag; the tray is on by default",
    )
    parser.add_argument(
        "--no-tray",
        action="store_true",
        help="do not start the tray icon or the pairing QR window",
    )
    parser.add_argument("--host", default="0.0.0.0")
    parser.add_argument("--tcp-port", type=int, default=config.TCP_PORT)
    parser.add_argument("--udp-port", type=int, default=config.UDP_PORT)
    parser.add_argument("--no-log-file", action="store_true")
    parser.add_argument(
        "--legacy",
        action="store_true",
        help="allow protocol v1 without TLS (insecure; only for old clients)",
    )
    args = parser.parse_args(argv)

    runtime_settings = SettingsStore(config.SETTINGS_PATH)
    config.PERFORMANCE_AUTOFIX = (
        runtime_settings.get("performance_mode") is True
    )
    setup_logging(
        not args.no_log_file,
        str(runtime_settings.get("log_level")),
    )

    if sys.platform != "win32":
        print("padserver needs Windows 10/11 (assumption A1)", file=sys.stderr)
        return 2

    tls_context = None
    fingerprint = None
    if not args.legacy:
        tls_context, fingerprint = build_tls_context()
    pin = args.pin or pairing.new_pin()
    session = build_pairing(pin, fingerprint)
    if not args.dry_run:
        inject.init()
        # M4: a previous hard kill may have left a button down; release once at startup.
        inject.release_all()

    pointer = configure_pointer(args.dry_run)
    performance_lines = [step.line() for step in configure_performance(args.dry_run)]
    lan_ips = local_ipv4_addresses()
    firewall_lines = apply_firewall(args.tcp_port, args.udp_port, args.dry_run)

    print_banner(
        session.pin,
        args.dry_run,
        args.tcp_port,
        args.udp_port,
        pointer,
        lan_ips,
        performance_lines,
        firewall_lines=firewall_lines,
        tray_hint=not args.dry_run and not args.no_tray,
        legacy=args.legacy,
        fingerprint=fingerprint,
    )

    # M6: optional packages. A missing one never stops the server; say what it affects.
    stats_provider = StatsProvider()
    for note in stats_provider.describe_support():
        print(f"  Note: {note}")
    if stats_provider.describe_support():
        print(flush=True)

    media_provider = media.WindowsMediaBackend()
    for note in media_provider.describe_support():
        print(f"  Note: {note}", flush=True)
    if media_provider.describe_support():
        print(flush=True)

    protocol_version = (
        config.LEGACY_PROTO_VERSION if args.legacy else config.PROTO_VERSION
    )
    receiver = udp_receiver.UdpReceiver(
        port=args.udp_port,
        host=args.host,
        dry_run=args.dry_run,
        protocol_version=protocol_version,
    )
    receiver.start()

    server = control.ControlServer(
        udp=receiver,
        pin=session.pin,
        host=args.host,
        tcp_port=args.tcp_port,
        udp_port=args.udp_port,
        dry_run=args.dry_run,
        stats=stats_provider,
        pairing_state=session,
        media_provider=media_provider,
        lan_ips=lan_ips,
        ssl_context=tls_context,
        legacy=args.legacy,
    )
    studio_ipc = localipc.LocalIpc(server.handle_local_request)

    # M7: discovery and the tray/QR window. They are on by default; --no-tray is the
    # headless switch and --dry-run still starts neither.
    discovery_service = start_discovery(
        args.tcp_port, lan_ips, args.dry_run, protocol_version
    )
    quit_requested = threading.Event()
    ui_enabled = not args.dry_run and not args.no_tray
    island_detail = "not started (headless)"
    if ui_enabled:
        tray_status = start_tray(
            session=session,
            tcp_port=args.tcp_port,
            lan_ips=lan_ips,
            firewall_lines=firewall_lines,
            quit_event=quit_requested,
            on_forget=server.drop_current_threadsafe,
        )
        if session.tokens.count() == 0:
            qr_status = start_pairing_window(
                session=session,
                tcp_port=args.tcp_port,
                lan_ips=lan_ips,
                firewall_lines=firewall_lines,
            )
        else:
            qr_status = qrwindow.WindowStatus(
                False,
                "not needed (a phone is already paired; use the tray's Pair phone)",
            )
        island_detail = start_island()
    else:
        reason = "--dry-run" if args.dry_run else "--no-tray"
        tray_status = tray.TrayStatus(False, f"not started ({reason})")
        qr_status = qrwindow.WindowStatus(False, f"not started ({reason})")

    ui_line = (
        f"tray {tray_status.detail}; QR window {qr_status.detail}; "
        f"Island {island_detail}"
    )
    print(f"  UI       : {ui_line}", flush=True)
    log.info("Startup UI: %s", ui_line)

    stop = threading.Event()
    if args.debug:
        start_debug_printer(receiver, stop)

    try:
        run_forever(
            server,
            quit_requested if ui_enabled else None,
            None if args.dry_run else studio_ipc,
        )
    finally:
        stop.set()
        if discovery_service is not None:
            discovery_service.stop()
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
