"""System-tray menu (Section 8, M7): Pair phone, Forget all phones, Start with Windows, Quit.

The tray is on by default now (plain `python -m padserver` shows it); `--no-tray` turns it
off. pystray and Pillow remain optional: without them the console server keeps running and
the startup line says what is missing. The tray loop runs on a daemon thread, so the
asyncio server (and Ctrl+C in console mode) is unchanged. Quit only asks the main thread to
stop; the normal shutdown path still restores the C-02 and C-14 Windows settings.
"""

from __future__ import annotations

import logging
import subprocess
import sys
import threading
from dataclasses import dataclass
from pathlib import Path

from . import config, pairing, qrwindow

log = logging.getLogger(__name__)


def studio_command_line(
    *, island: bool = False, frozen: bool | None = None,
    executable: str | None = None,
) -> list[str]:
    is_frozen = getattr(sys, "frozen", False) if frozen is None else frozen
    program = executable or sys.executable
    if is_frozen:
        return [program, "--island" if island else "--studio"]
    arguments = [program, "-m", "padstudio"]
    if island:
        arguments.append("--island")
    return arguments


@dataclass(frozen=True)
class TrayStatus:
    """Whether the icon really appeared, in words a user can act on (Section 8)."""

    started: bool
    detail: str

    def __bool__(self) -> bool:
        return self.started


def pairing_info(
    session: pairing.PairingSession, tcp_port: int, lan_ips: list[str]
) -> pairing.PairingInfo:
    """The same IP/port/PIN/name for the tray QR window and the startup QR window."""
    host = lan_ips[0] if lan_ips else ""
    return pairing.PairingInfo(
        host=host,
        port=tcp_port,
        pin=session.pin,
        name=config.PC_NAME,
        fingerprint=session.certificate_fingerprint,
    )


def start(
    session: pairing.PairingSession,
    tcp_port: int,
    lan_ips: list[str],
    firewall_lines: list[str],
    quit_event: threading.Event,
    on_forget=None,
) -> TrayStatus:
    """Start the tray on a background thread. Returns why it did or did not appear."""
    try:
        import pystray
        from PIL import Image, ImageDraw
    except ImportError as exc:
        return TrayStatus(
            False,
            f"not started ({exc}; pip install pystray pillow)",
        )

    try:
        image = _icon_image(Image, ImageDraw)

        def on_pair(icon=None, item=None):
            session.open_pair_window()
            info = pairing_info(session, tcp_port, lan_ips)
            status = qrwindow.show_pairing_window(
                info, firewall_lines, on_close=session.close_pair_window
            )
            if not status.started:
                session.close_pair_window()
            log.info("QR window from the tray: %s", status.detail)
            print(f"  Tray: QR window {status.detail}.", flush=True)

        def on_forget_phones(icon=None, item=None):
            count = session.tokens.forget_all()
            if on_forget is not None:
                on_forget()
            print(f"  Tray: forgot {count} paired phone(s).", flush=True)

        def on_open_studio(icon=None, item=None):
            try:
                argv = studio_command_line()
                subprocess.Popen(argv, shell=False)
            except OSError as exc:
                log.warning("could not open padstudio: %s", exc)

        def on_toggle_island(icon=None, item=None):
            try:
                argv = studio_command_line(island=True)
                subprocess.Popen(argv, shell=False)
            except OSError as exc:
                log.warning("could not open the Island: %s", exc)

        def on_reset_island_position(icon=None, item=None):
            try:
                from padstudio.core.settings import (
                    SettingsStore,
                    reset_island_position,
                )

                reset_island_position(SettingsStore(config.SETTINGS_PATH))
                print("  Tray: Island position reset.", flush=True)
            except (OSError, ImportError) as exc:
                log.error("could not reset the Island position: %s", exc)
                print(
                    f"  Tray: could not reset the Island position: {exc}",
                    flush=True,
                )

        def on_autostart(icon=None, item=None):
            wanted = not autostart_enabled()
            if set_autostart(wanted):
                print(
                    f"  Tray: Start with Windows is {'on' if wanted else 'off'}.",
                    flush=True,
                )
            else:
                print("  Tray: could not change the Windows Run key.", flush=True)
            try:
                icon.update_menu()
            except Exception:
                pass

        def on_quit(icon=None, item=None):
            log.info("tray Quit")
            try:
                icon.stop()
            except Exception:
                pass
            quit_event.set()

        menu = pystray.Menu(
            pystray.MenuItem("Pair phone", on_pair, default=True),
            pystray.MenuItem("Open padstudio", on_open_studio),
            pystray.MenuItem("Show Island", on_toggle_island),
            pystray.MenuItem("Reset Island position", on_reset_island_position),
            pystray.MenuItem("Forget all phones", on_forget_phones),
            pystray.MenuItem(
                "Start with Windows", on_autostart, checked=lambda item: autostart_enabled()
            ),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem("Quit", on_quit),
        )
        icon = pystray.Icon("PadRemote", image, "PadRemote", menu)
    except Exception as exc:  # a broken icon must never stop the server
        return TrayStatus(False, f"not started ({exc})")

    ready = threading.Event()
    failed: list[str] = []

    def setup(tray_icon):
        tray_icon.visible = True
        ready.set()

    def run() -> None:
        try:
            icon.run(setup=setup)
        except Exception as exc:  # a tray failure must never stop the server
            failed.append(str(exc) or type(exc).__name__)
            ready.set()
            log.warning("tray stopped: %s", exc)

    threading.Thread(target=run, name="padremote-tray", daemon=True).start()
    if not ready.wait(config.UI_START_TIMEOUT_S):
        return TrayStatus(
            False, f"did not appear within {config.UI_START_TIMEOUT_S:g} s"
        )
    if failed:
        return TrayStatus(False, f"not started ({failed[0]})")
    return TrayStatus(True, "started")


def _icon_image(Image, ImageDraw):
    image = Image.new("RGBA", (64, 64), (0, 0, 0, 0))
    draw = ImageDraw.Draw(image)
    draw.rounded_rectangle((6, 6, 58, 58), radius=14, fill=(32, 32, 36, 255))
    draw.ellipse((20, 20, 44, 44), fill=(80, 200, 120, 255))
    return image


# --- Start with Windows (HKCU Run key, no admin needed) ---
def autostart_enabled() -> bool:
    try:
        import winreg
    except ImportError:
        return False
    try:
        with winreg.OpenKey(
            winreg.HKEY_CURRENT_USER, config.REGISTRY_RUN_KEY
        ) as key:
            value, _ = winreg.QueryValueEx(key, config.AUTOSTART_VALUE)
            return bool(value)
    except OSError:
        return False


def set_autostart(wanted: bool) -> bool:
    try:
        import winreg
    except ImportError:
        return False
    try:
        with winreg.OpenKey(
            winreg.HKEY_CURRENT_USER,
            config.REGISTRY_RUN_KEY,
            0,
            winreg.KEY_SET_VALUE,
        ) as key:
            if wanted:
                winreg.SetValueEx(
                    key, config.AUTOSTART_VALUE, 0, winreg.REG_SZ, autostart_command()
                )
            else:
                try:
                    winreg.DeleteValue(key, config.AUTOSTART_VALUE)
                except FileNotFoundError:
                    pass
        return True
    except OSError as exc:
        log.warning("could not write the Run key: %s", exc)
        return False


def autostart_command() -> str:
    """The exact command the Run key starts: this interpreter, this server, --tray."""
    if getattr(sys, "frozen", False):  # M10's .exe
        return subprocess.list2cmdline([sys.executable, "--tray"])
    server_dir = Path(__file__).resolve().parents[1]
    python = Path(sys.executable)
    windowed = python.with_name("pythonw.exe")
    exe = str(windowed if windowed.exists() else python)
    code = (
        f"import sys;sys.path.insert(0,{str(server_dir)!r});"
        "from padserver.__main__ import main;main(['--tray'])"
    )
    return subprocess.list2cmdline([exe, "-c", code])
