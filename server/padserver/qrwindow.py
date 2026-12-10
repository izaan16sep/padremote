"""The tray's "Pair phone" QR window (Section 4.3, M7).

The window runs on its own daemon thread with its own Tk root, so closing it never
stops the server. `qrcode`, Pillow and tkinter are optional: if one is missing the same
window (or the console) still shows the IP, port and PIN to type by hand.
"""

from __future__ import annotations

import logging
import threading

from .pairing import PairingInfo

log = logging.getLogger(__name__)


def show_pairing_window(info: PairingInfo, notes: list[str] | None = None) -> None:
    """Open the window on a new daemon thread and return immediately."""
    thread = threading.Thread(
        target=_run,
        args=(info, list(notes or [])),
        name="pair-window",
        daemon=True,
    )
    thread.start()


def plain_text(info: PairingInfo, notes: list[str] | None = None) -> str:
    lines = [
        "PadRemote - pair this phone",
        f"PC name : {info.name}",
        f"PC IP   : {info.host or 'not found - run ipconfig'}",
        f"TCP port: {info.port}",
        f"PIN     : {info.pin}",
        "",
        "On the phone: open PadRemote, tap the status pill, then Scan QR code",
        "or type the IP and the PIN above.",
    ]
    for note in notes or []:
        lines.extend(["", note])
    return "\n".join(lines)


def _run(info: PairingInfo, notes: list[str]) -> None:
    try:
        import tkinter as tk
        from tkinter import font as tkfont
    except ImportError:
        print("\n" + plain_text(info, notes) + "\n", flush=True)
        return

    try:
        root = tk.Tk()
    except Exception as exc:  # no display, Tcl error, ...
        print(f"\n  Note: could not open the QR window ({exc}).\n", flush=True)
        print(plain_text(info, notes) + "\n", flush=True)
        return

    root.title(f"PadRemote - pair phone (PIN {info.pin})")
    frame = tk.Frame(root, padx=18, pady=14)
    frame.pack(fill="both", expand=True)

    tk.Label(
        frame,
        text=f"Pair with {info.name}",
        font=("Segoe UI", 14, "bold"),
    ).pack(anchor="w")

    photo = _qr_photo(tk, info)
    if photo is not None:
        label = tk.Label(frame, image=photo)
        label.image = photo  # keep a reference, or Tk drops the image
        label.pack(pady=10)
    else:
        tk.Label(
            frame,
            text="QR code unavailable (pip install qrcode pillow).\nType the IP and PIN below.",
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

    tk.Button(frame, text="Close", width=12, command=root.destroy).pack(pady=(12, 0))
    try:
        root.attributes("-topmost", True)
        root.after(400, lambda: root.attributes("-topmost", False))
    except Exception:
        pass
    root.mainloop()


def _qr_photo(tk, info: PairingInfo):
    """A Tk image of the pairing URI, or None when qrcode/Pillow is missing."""
    try:
        import qrcode
        from PIL import ImageTk
    except ImportError as exc:
        log.info("QR image unavailable: %s", exc)
        return None

    try:
        qr = qrcode.QRCode(border=2, box_size=8)
        qr.add_data(info.uri())
        qr.make(fit=True)
        image = qr.make_image(fill_color="black", back_color="white").get_image()
        return ImageTk.PhotoImage(image)
    except Exception as exc:  # a missing optional piece must not break the window
        log.info("QR image could not be drawn: %s", exc)
        return None
