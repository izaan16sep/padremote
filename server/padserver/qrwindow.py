"""The pairing QR window (Section 4.3, M7).

It opens automatically at startup when no phone is paired yet and from the tray's
"Pair phone" item. The window runs on its own daemon thread with its own Tk root, so
closing it never stops the server. `qrcode`, Pillow and tkinter are optional: if one is
missing the same window (or the console) still shows the IP, port and PIN to type by hand.
"""

from __future__ import annotations

import logging
import threading
from dataclasses import dataclass

from . import config
from .pairing import PairingInfo

log = logging.getLogger(__name__)


@dataclass(frozen=True)
class WindowStatus:
    """Whether the window really opened, in words a user can act on (Section 8)."""

    started: bool
    detail: str

    def __bool__(self) -> bool:
        return self.started


def show_pairing_window(
    info: PairingInfo,
    notes: list[str] | None = None,
    on_close=None,
) -> WindowStatus:
    """Open the window on a new daemon thread and report whether it appeared."""
    ready = threading.Event()
    result: list[WindowStatus] = []
    thread = threading.Thread(
        target=_run,
        args=(info, list(notes or []), ready, result, on_close),
        name="pair-window",
        daemon=True,
    )
    thread.start()
    if not ready.wait(config.UI_START_TIMEOUT_S):
        return WindowStatus(
            False, f"did not appear within {config.UI_START_TIMEOUT_S:g} s"
        )
    return result[0] if result else WindowStatus(False, "could not confirm it started")


def plain_text(info: PairingInfo, notes: list[str] | None = None) -> str:
    lines = [
        "PadRemote - pair this phone",
        f"PC name : {info.name}",
        f"PC IP   : {info.host or 'not found - run ipconfig'}",
        f"TCP port: {info.port}",
        f"PIN     : {info.pin}",
        *([f"TLS SHA-256: {info.fingerprint}"] if info.fingerprint else []),
        "",
        "On the phone: open PadRemote, tap the status pill, then Scan QR code",
        "or type the IP, PIN and TLS fingerprint above.",
    ]
    for note in notes or []:
        lines.extend(["", note])
    return "\n".join(lines)


def _run(
    info: PairingInfo,
    notes: list[str],
    ready: threading.Event,
    result: list[WindowStatus],
    on_close=None,
) -> None:
    try:
        import tkinter as tk
        from tkinter import font as tkfont
    except ImportError as exc:
        print("\n" + plain_text(info, notes) + "\n", flush=True)
        result.append(
            WindowStatus(
                False,
                f"not started (tkinter is missing: {exc}); the details are in the console",
            )
        )
        ready.set()
        return

    try:
        root = tk.Tk()
    except Exception as exc:  # no display, Tcl error, ...
        print(f"\n  Note: could not open the QR window ({exc}).\n", flush=True)
        print(plain_text(info, notes) + "\n", flush=True)
        result.append(WindowStatus(False, f"not started (could not open a window: {exc})"))
        ready.set()
        return

    try:
        detail = _build_window(tk, tkfont, root, info, notes, on_close)
    except Exception as exc:  # a broken optional piece must not break the server
        log.warning("could not build the QR window: %s", exc)
        try:
            root.destroy()
        except Exception:
            pass
        result.append(WindowStatus(False, f"not started ({exc})"))
        ready.set()
        return

    result.append(WindowStatus(True, detail))
    ready.set()
    try:
        root.mainloop()
    except Exception as exc:
        log.warning("the QR window stopped: %s", exc)


def _build_window(tk, tkfont, root, info: PairingInfo, notes: list[str],
                  on_close=None) -> str:
    root.title(f"PadRemote - pair phone (PIN {info.pin})")
    frame = tk.Frame(root, padx=18, pady=14)
    frame.pack(fill="both", expand=True)

    tk.Label(
        frame,
        text=f"Pair with {info.name}",
        font=("Segoe UI", 14, "bold"),
    ).pack(anchor="w")

    photo = None
    qr_reason = ""
    if info.host:
        photo, qr_reason = _qr_photo(tk, info)
    else:
        qr_reason = "no LAN IP found - run ipconfig"

    if photo is not None:
        label = tk.Label(frame, image=photo)
        label.image = photo  # keep a reference, or Tk drops the image
        label.pack(pady=10)
    else:
        tk.Label(
            frame,
            text=f"QR code unavailable ({qr_reason}).\nType the IP and PIN below.",
            justify="left",
            fg="#8a2b2b",
        ).pack(anchor="w", pady=(10, 0))

    body = [
        f"PC IP    {info.host or 'not found - run ipconfig'}",
        f"TCP port {info.port}",
        f"PIN      {info.pin}",
    ]
    tk.Label(
        frame,
        text="\n".join(body),
        font=("Consolas", 11),
        justify="left",
    ).pack(anchor="w")

    tk.Label(
        frame,
        text="On the phone: tap the status pill, then Scan QR code - or type the IP and PIN.",
        wraplength=420,
        justify="left",
    ).pack(anchor="w", pady=(8, 0))

    if notes:
        tk.Label(
            frame,
            text="\n".join(notes),
            font=tkfont.Font(family="Consolas", size=8),
            wraplength=460,
            justify="left",
            fg="#444444",
        ).pack(anchor="w", pady=(10, 0))

    def close_window() -> None:
        if on_close is not None:
            on_close()
        root.destroy()

    tk.Button(frame, text="Close", width=12, command=close_window).pack(pady=(12, 0))
    try:
        root.attributes("-topmost", True)
        root.after(400, lambda: root.attributes("-topmost", False))
    except Exception:
        pass

    if photo is not None:
        return "opened (QR image ready)"
    return f"opened (text only: {qr_reason})"


def _qr_photo(tk, info: PairingInfo):
    """A Tk image of the pairing URI, or (None, reason) when it cannot be drawn."""
    try:
        import qrcode
        from PIL import ImageTk
    except ImportError as exc:
        log.info("QR image unavailable: %s", exc)
        return None, "qrcode or Pillow is missing - pip install qrcode pillow"

    try:
        qr = qrcode.QRCode(border=2, box_size=8)
        qr.add_data(info.uri())
        qr.make(fit=True)
        image = qr.make_image(fill_color="black", back_color="white").get_image()
        return ImageTk.PhotoImage(image), ""
    except Exception as exc:  # a missing optional piece must not break the window
        log.info("QR image could not be drawn: %s", exc)
        return None, f"could not draw the QR code: {exc}"
