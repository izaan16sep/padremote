from __future__ import annotations

import argparse
import shutil
import sys
from pathlib import Path


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(prog="padstudio")
    parser.add_argument("--studio", action="store_true")
    parser.add_argument("--background", action="store_true")
    parser.add_argument("--island", action="store_true")
    parser.add_argument("--safe", action="store_true")
    parser.add_argument("--headless", action="store_true")
    parser.add_argument("--page", choices=(
        "home", "phone", "island", "looks", "widgets",
        "wallpapers", "tools", "scenes", "settings",
    ))
    parser.add_argument("--selftest", action="store_true")
    parser.add_argument("--snapshot", choices=("island-page", "island-preview"))
    parser.add_argument("--out", type=Path)
    parser.add_argument(
        "--island-style",
        choices=(
            "notch", "float", "twin", "cards", "fluent", "neon",
            "paper", "pastel", "terminal", "line",
        ),
    )
    parser.add_argument(
        "--preview-state",
        choices=("resting", "volume", "brightness", "open"),
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    if args.safe and not args.island:
        raise SystemExit("--safe requires --island")
    if args.background and (args.island or not args.studio):
        raise SystemExit("--background requires --studio")
    if args.snapshot:
        if args.safe:
            raise SystemExit("--safe is only valid when starting the Island")
        return _capture_snapshot(
            args.snapshot,
            args.out or Path("island-page.png"),
            args.island_style,
            args.preview_state,
        )
    if args.out is not None or args.island_style or args.preview_state:
        raise SystemExit("--out, --island-style, and --preview-state require --snapshot")
    if args.headless:
        return 0
    if args.selftest:
        from .review.selftest import run_selftest

        return 0 if run_selftest() else 1
    from padserver import config
    from .core.single_instance import SingleInstance
    guard = None
    if args.island:
        guard = SingleInstance(config.DATA_DIR / "padstudio-island.lock")
        if not guard.acquire():
            return 0
    try:
        from .ui.app import run
    except ImportError as exc:
        print(f"padstudio UI unavailable: {exc}", file=sys.stderr)
        if guard is not None:
            guard.release()
        return 2
    try:
        return run(
            island=args.island, page=args.page, safe=args.safe,
            background=args.background,
        )
    finally:
        if guard is not None:
            guard.release()


def _capture_snapshot(
    snapshot: str,
    output: Path,
    island_style: str | None = None,
    preview_state: str | None = None,
) -> int:
    if snapshot not in {"island-page", "island-preview"}:
        raise ValueError(f"Unknown snapshot: {snapshot}")
    from tempfile import TemporaryDirectory

    from PySide6.QtCore import QObject, Signal
    from PySide6.QtWidgets import QApplication, QMainWindow

    from padserver import config as server_config
    from .core.settings import SettingsStore
    from .core.theme.library import LookLibrary
    from .core.theme.model import Overrides
    from .review.fonts import configure_review_font
    from .ui.pages.island import IslandPage
    from .ui.services.models import (
        MediaSnapshot, PhoneSnapshot, Snapshot, SystemSnapshot,
    )
    from .ui.shell.pages import Page
    from .ui.shell.window import StudioShell
    from .ui.theme_manager import ThemeManager

    class SnapshotHub(QObject):
        snapshot_changed = Signal(object)

        def __init__(self) -> None:
            super().__init__()
            self.snapshot = Snapshot(
                PhoneSnapshot(), MediaSnapshot(), SystemSnapshot(),
            )

    app = QApplication.instance() or QApplication([])
    app.setQuitOnLastWindowClosed(False)
    configure_review_font(app)
    repository = Path(__file__).resolve().parents[2]
    with TemporaryDirectory(prefix="padremote-snapshot-") as temporary:
        temp = Path(temporary)
        settings_path = temp / "settings.json"
        if server_config.SETTINGS_PATH.is_file():
            settings_path.write_bytes(server_config.SETTINGS_PATH.read_bytes())
        settings = SettingsStore(settings_path)
        if island_style is not None:
            settings.set("island_style", island_style)
        if snapshot == "island-preview":
            settings.set("island_scale", 100)
        custom_looks = server_config.DATA_DIR / "looks"
        if custom_looks.is_dir():
            shutil.copytree(custom_looks, temp / "looks")
        library = LookLibrary(
            repository / "server" / "padstudio" / "data" / "looks",
            temp / "looks",
        )
        theme_manager = ThemeManager(library)
        theme_manager.attach(app)
        look_id = settings.get("look_id")
        overrides = Overrides(
            accent=settings.get("look_accent"),
            material=settings.get("look_material"),
            roundness=settings.get("look_roundness"),
        )
        result = theme_manager.apply(
            look_id if isinstance(look_id, str) else "midnight",
            overrides,
        )
        if result.rejected:
            theme_manager.apply("midnight")
        page_ids = (
            "home", "phone", "island", "looks", "widgets",
            "wallpapers", "tools", "scenes", "settings",
        )
        factories = {
            page_id: (lambda selected=page_id: Page(selected))
            for page_id in page_ids
        }
        factories["island"] = lambda: IslandPage(
            settings, theme_manager, lambda _page_id: None,
        )
        shell = StudioShell(
            settings, SnapshotHub(), theme_manager, factories,
            initial_page="island",
        )
        island_page = shell.router.page("island")
        if preview_state is not None:
            island_page.preview_stage.set_mode(preview_state)
        window = QMainWindow()
        window.setCentralWidget(shell)
        window.resize(1100, 900)
        window.show()
        app.processEvents()
        app.processEvents()
        output.parent.mkdir(parents=True, exist_ok=True)
        target = (
            window
            if snapshot == "island-page"
            else island_page.preview_stage.stage_canvas
        )
        saved = target.grab().save(str(output), "PNG")
        window.close()
        app.processEvents()
    if not saved:
        raise OSError(f"Could not write snapshot image: {output}")
    print(output.resolve())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
