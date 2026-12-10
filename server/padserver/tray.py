"""System-tray menu (Section 8, M7): Pair phone, Forget all phones, Start with Windows, Quit.

pystray and Pillow are optional. Without them the console server keeps running; the
console prints a plain sentence saying what is missing. The tray loop runs on a daemon
thread, so the asyncio server (and Ctrl+C in console mode) is unchanged. Quit only asks
the main thread to stop; the normal shutdown path still restores the C-02 and C-14
Windows settings.
"""

from __future__ import annotations

import logging
import subprocess
import sys
import threading
from pathlib import Path

from . import config, pairing, qrwindow

log = logging.getLogger(__name__)


def start(
    session: pairing.PairingSession,
    tcp_port: int,
    lan_ips: list[str],
    firewall_lines: list[str],
    quit_event: threading.Event,
    on_forget=None,
) -> bool:
    """Start the tray on a background thread. Returns False (with a note) if unavailable."""
    try:
        import pystray
        from PIL import Image, ImageDraw
    except ImportError:
        print(
            "  Note: pystray or Pillow is not installed, so there is no tray icon. "
            "Install them with: pip install pystray pillow\n"
            "        The console server still works; use the PIN printed above.",
            flush=True,
        )
        return False

    host = lan_ips[0] if lan_ips else ""
    info = pairing.PairingInfo(host=host, port=tcp_port, pin=session.pin, name=config.PC_NAME)
    image = _icon_image(Image, ImageDraw)

    def on_pair(icon=None, item=None):
        qrwindow.show_pairing_window(info, firewall_lines)

    def on_forget_phones(icon=None, item=None):
        count = session.tokens.forget_all()
        if on_forget is not None:
            on_forget()
        print(f"  Tray: forgot {count} paired phone(s).", flush=True)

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
        pystray.MenuItem("Forget all phones", on_forget_phones),
        pystray.MenuItem("Start with Windows", on_autostart, checked=lambda item: autostart_enabled()),
        pystray.Menu.SEPARATOR,
        pystray.MenuItem("Quit", on_quit),
    )
    icon = pystray.Icon("PadRemote", image, "PadRemote", menu)

    def run() -> None:
        try:
            icon.run()
        except Exception as exc:  # a tray failure must never stop the server
            log.warning("tray stopped: %s", exc)
            print(f"  Note: the tray icon stopped ({exc}). The server keeps running.", flush=True)

    threading.Thread(target=run, name="padremote-tray", daemon=True).start()
    print("  Tray      : running (right-click the PadRemote icon -> Pair phone)", flush=True)
    return True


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
