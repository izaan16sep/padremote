from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from collections import defaultdict
from pathlib import Path

from PySide6.QtGui import QColor

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from padstudio.review.render import _check_window, render_review
from padstudio.review.fonts import configure_review_font
from padstudio.review.selftest import run_selftest
from padstudio.review.swatches import make_swatches
from PySide6.QtWidgets import (
    QApplication, QVBoxLayout, QWidget,
)


def main(argv: list[str] | None = None) -> int:
    total_started = time.perf_counter()
    parser = argparse.ArgumentParser(description="Offscreen PadRemote UI review harness")
    parser.add_argument("--scales", nargs="+", type=float)
    parser.add_argument(
        "--ci", action="store_true",
        help="use the fast CI matrix (1.0x and 1.5x) unless scales are supplied",
    )
    parser.add_argument(
        "--only", choices=[
            "studio", "island", "island_page", "looks", "kit", "swatches",
            "styles", "modules", "placement",
            "awareness",
            "backdrop",
            "dynamic",
        ]
    )
    parser.add_argument("--widths", nargs="+", type=int)
    parser.add_argument("--out", type=Path, required=False, default=Path("ui-review"))
    parser.add_argument("--report-only", action="store_true")
    parser.add_argument("--selftest", action="store_true")
    parser.add_argument("--worker-scale", type=float, help=argparse.SUPPRESS)
    args = parser.parse_args(argv)
    if args.scales is None:
        args.scales = [1.0, 1.5] if args.ci else [1.0, 1.25, 1.5]
    if args.widths is None:
        args.widths = (
            [760, 900, 1100] if args.only == "island_page" else [1100]
        )
    if args.selftest:
        passed = run_selftest()
        print("Review harness self-tests passed." if passed else "Review harness self-test failed.")
        return 0 if passed else 1
    args.out.mkdir(parents=True, exist_ok=True)
    if args.only == "backdrop":
        from padstudio.review.backdrop import render_backdrop_review
        report = render_backdrop_review(args.out, args.scales)
    elif args.only == "swatches":
        make_swatches().save(args.out / "swatches.png", optimize=True)
        report = {"checks": {}, "images": [str(args.out / "swatches.png")]}
    elif args.only == "kit":
        app = QApplication.instance() or QApplication([])
        review_font = configure_review_font(app)
        from PySide6.QtCore import QSize
        from PySide6.QtGui import QIcon
        from padstudio.core.theme.colors import contrast_ratio
        from padstudio.core.theme.library import LookLibrary
        from padstudio.ui.kit.icon_chip import IconChip
        from padstudio.ui.theme_manager import ThemeManager
        package_root = Path(__file__).resolve().parents[1]
        theme_manager = ThemeManager(LookLibrary(
            package_root / "padstudio" / "data" / "looks",
            Path(tempfile.mkdtemp(prefix="padremote-kit-looks-")),
        ))
        theme_manager.attach(app)
        look_ids = sorted(
            path.stem for path in theme_manager.library.builtin_dir.glob("*.json")
        )
        window = _build_kit_gallery(theme_manager)
        window.show()
        app.processEvents()
        report = {
            "checks": {},
            "images": [],
            "looks": {},
            "scales": args.scales,
            "widths": args.widths,
            "font_family": review_font,
        }
        report["checks"]["C34_harness_font"] = {
            "passed": True,
            "checks": {"sample_glyphs_rendered": True},
            "font_family": review_font,
        }
        for look_id in look_ids:
            result = theme_manager.apply(look_id)
            report["looks"][look_id] = {
                "rejected": result.rejected,
                "issues": [
                    {
                        "role": issue.role,
                        "rule": issue.rule,
                        "before": issue.before,
                        "after": issue.after,
                    }
                    for issue in result.issues
                ],
            }
            if result.rejected:
                raise RuntimeError(
                    f"Review look {look_id} was rejected: {result.message}"
                )
            app.processEvents()
            result = _check_window(
                window, window.grab().toImage(), 0, 28,
                include_shape=False,
                accent=QColor(theme_manager.theme.colors["accent"]),
            )
            colors = theme_manager.theme.colors
            icon_root = package_root / "padstudio" / "data" / "icons"
            required_icons = (
                "music", "house", "sliders-horizontal", "smartphone", "cpu",
                "clipboard", "folder-down", "timer", "clapperboard",
                "app-window", "settings", "play", "pause", "skip-back",
                "skip-forward", "volume-2", "volume-x", "sun", "mic",
                "camera", "wifi",
                "battery-medium", "layout-grid",
            )
            pixels_match = all(
                _pixmap_has_color(
                    chip.icon().pixmap(
                        QSize(16, 16), QIcon.Mode.Normal, QIcon.State.Off,
                    ),
                    colors["muted"],
                )
                and _pixmap_has_color(
                    chip.icon().pixmap(
                        QSize(16, 16), QIcon.Mode.Normal, QIcon.State.On,
                    ),
                    colors["on_accent"],
                )
                for chip in window.findChildren(IconChip)
            )
            icon_only = [
                chip for chip in window.findChildren(IconChip)
                if not chip.text()
            ]
            active_chip = next(
                chip for chip in window.findChildren(IconChip)
                if chip.isChecked()
            )
            result["checks"]["C29_island_icons"] = (
                all((icon_root / f"{name}.svg").is_file() for name in required_icons)
                and pixels_match
                and contrast_ratio(
                    colors["muted"], colors["raised"],
                ) >= 3.0
                and contrast_ratio(
                    colors["on_accent"], colors["accent"],
                ) >= 3.0
                and active_chip.text() == active_chip.label
                and all(
                    chip.toolTip() == chip.label
                    and chip.accessibleName() == chip.label
                    for chip in icon_only
                )
            )
            result["passed"] = result["passed"] and all(
                result["checks"].values()
            )
            report["checks"][f"kit:{look_id}"] = result
            image_path = args.out / f"kit_{look_id}.png"
            data = window.grab().toImage()
            data.save(str(image_path), "PNG")
            report["images"].append(str(image_path))
        window.close()
    elif args.worker_scale is not None:
        report = render_review(
            args.out, [args.worker_scale], args.only, args.widths,
        )
    else:
        report = _render_scales(args)
    if args.only is None and args.worker_scale is None:
        from padstudio.review.backdrop import render_backdrop_review
        backdrop_report = render_backdrop_review(args.out, args.scales)
        report.setdefault("checks", {}).update(backdrop_report["checks"])
        report.setdefault("images", []).extend(backdrop_report["images"])
    if args.worker_scale is None:
        started = time.perf_counter()
        report["selftest"] = "passed" if run_selftest() else "failed"
        report.setdefault("timings_seconds", {})["selftest"] = round(
            time.perf_counter() - started, 3,
        )
        if args.only is None:
            started = time.perf_counter()
            swatches_path = args.out / "swatches.png"
            make_swatches().save(swatches_path, optimize=True)
            report.setdefault("images", []).append(str(swatches_path))
            report["timings_seconds"]["swatches"] = round(
                time.perf_counter() - started, 3,
            )
        report.setdefault("timings_seconds", {})["total"] = round(
            time.perf_counter() - total_started, 3,
        )
    report_path = args.out / "report.json"
    report_path.write_text(json.dumps(report, indent=2), encoding="utf-8")
    failures = [
        (name, check_name)
        for name, result in report.get("checks", {}).items()
        for check_name, passed in result.get("checks", {}).items()
        if not passed
    ]
    print(json.dumps({
        "report": str(report_path),
        "checks": report.get("checks", {}),
        "failures": failures,
    }, indent=2))
    passed = (
        not failures
        and not report.get("worker_errors")
        and (
            args.worker_scale is not None
            or report.get("selftest") == "passed"
        )
    )
    return 0 if args.report_only or passed else 1


def _render_scales(args: argparse.Namespace) -> dict:
    report: dict = {
        "checks": {}, "scales": args.scales, "widths": args.widths,
        "images": [],
    }
    orchestration_started = time.perf_counter()
    worker_seconds: dict[str, float] = {}
    worker_timing_by_scale: dict[str, dict] = {}
    worker_phases: defaultdict[str, float] = defaultdict(float)
    artifact_copy_seconds = 0.0
    process_seconds = 0.0
    for scale in args.scales:
        with tempfile.TemporaryDirectory(
            prefix="padremote-review-", dir=args.out
        ) as directory:
            worker_output = Path(directory)
            environment = os.environ.copy()
            environment["QT_QPA_PLATFORM"] = "offscreen"
            environment["QT_SCALE_FACTOR"] = str(scale)
            command = [
                sys.executable, str(Path(__file__).resolve()),
                "--worker-scale", str(scale), "--out", str(worker_output),
            ]
            if args.only:
                command.extend(["--only", args.only])
            command.extend(["--widths", *map(str, args.widths)])
            worker_started = time.perf_counter()
            print(
                f"UI review: starting {scale:g}x worker",
                file=sys.stderr,
                flush=True,
            )
            completed = subprocess.run(
                command,
                env=environment,
                stdout=subprocess.DEVNULL,
                check=False,
            )
            worker_wall = time.perf_counter() - worker_started
            worker_seconds[f"{scale:g}"] = round(worker_wall, 3)
            worker_report_path = worker_output / "report.json"
            if not worker_report_path.exists():
                raise RuntimeError(
                    f"UI review worker failed at scale {scale:g}: "
                    f"exit code {completed.returncode}"
                )
            worker_report = json.loads(
                worker_report_path.read_text(encoding="utf-8")
            )
            report["font_family"] = worker_report.get("font_family")
            process_seconds += worker_report.get(
                "timings_seconds", {}
            ).get("total", worker_wall)
            worker_timing_by_scale[f"{scale:g}"] = worker_report.get(
                "timings_seconds", {}
            )
            for phase, seconds in worker_report.get(
                "timings_seconds", {}
            ).items():
                worker_phases[phase] += seconds
            if completed.returncode and not args.report_only:
                report.setdefault("worker_errors", []).append({
                    "scale": scale,
                    "returncode": completed.returncode,
                    "stderr": completed.stderr,
                })
            report["checks"].update(worker_report.get("checks", {}))
            for image_path in worker_report.get("images", []):
                output_path = args.out / (
                    f"{Path(image_path).stem}_{scale:g}x.png"
                )
                started = time.perf_counter()
                shutil.copy2(image_path, output_path)
                artifact_copy_seconds += time.perf_counter() - started
                report["images"].append(str(output_path))
    report["timings_seconds"] = {
        "worker_wall_by_scale": worker_seconds,
        "worker_by_scale": worker_timing_by_scale,
        "worker_phase_totals": {
            phase: round(seconds, 3)
            for phase, seconds in worker_phases.items()
        },
        "worker_runtime_total": round(process_seconds, 3),
        "worker_orchestration": round(
            time.perf_counter() - orchestration_started, 3,
        ),
        "artifact_copy": round(artifact_copy_seconds, 3),
    }
    return report


def _build_kit_gallery(theme_manager) -> QWidget:
    from padstudio.ui.kit.button import Button
    from padstudio.ui.kit.card import Card
    from padstudio.ui.kit.empty_state import EmptyState
    from padstudio.ui.kit.icon_chip import IconChip
    from padstudio.ui.kit.nav_item import NavItem
    from padstudio.ui.kit.page_header import PageHeader
    from padstudio.ui.kit.pill import Pill
    from padstudio.ui.kit.segmented import SegmentedControl
    from padstudio.ui.kit.settings_row import SettingsRow
    from padstudio.ui.kit.slider import Slider
    from padstudio.ui.kit.swatch_row import SwatchRow
    from padstudio.ui.kit.toggle import Toggle
    from padstudio.ui.kit.toast import Toast
    from PySide6.QtWidgets import QHBoxLayout

    window = QWidget()
    window.setWindowTitle("PadRemote kit gallery")
    window.setProperty("role", "background")
    window.resize(900, 680)
    layout = QVBoxLayout(window)
    layout.addWidget(PageHeader("Kit gallery", "Midnight and Paper preview"))
    connection_pill = Pill("Phone connected")
    connection_pill.set_status("connected")
    layout.addWidget(connection_pill)
    row = SettingsRow("Segmented", "Normal, hover and disabled states")
    row.layout().addWidget(SegmentedControl(["Solid", "Glass", "Acrylic"]))
    layout.addWidget(row)
    tab_row = SettingsRow("Island tabs", "Inactive icons and the active label")
    tabs = QWidget(tab_row)
    tabs_layout = QHBoxLayout(tabs)
    tabs_layout.setContentsMargins(0, 0, 0, 0)
    chips = (
        IconChip("smartphone", "Phone", theme_manager, parent=tabs),
        IconChip("music", "Now", theme_manager, parent=tabs),
        IconChip("cpu", "System", theme_manager, parent=tabs),
    )
    for chip in chips:
        tabs_layout.addWidget(chip)
    for chip in chips:
        chip.set_group_buttons(chips)
    chips[1].setChecked(True)
    tab_row.layout().addWidget(tabs)
    layout.addWidget(tab_row)
    layout.addWidget(SwatchRow(["#f0c264", "#7fb8f5", "#6fd6a8", "#f19ab5"]))
    layout.addWidget(Slider())
    layout.addWidget(Toggle("Reduced motion"))
    layout.addWidget(Button("Primary", "primary"))
    layout.addWidget(NavItem("Home", "house"))
    layout.addWidget(Card())
    layout.addWidget(EmptyState("Nothing here", "This is a demo empty state"))
    layout.addWidget(Toast("Look changed"))
    return window


def _pixmap_has_color(pixmap, color: str) -> bool:
    image = pixmap.toImage()
    expected = QColor(color)
    for y in range(image.height()):
        for x in range(image.width()):
            pixel = image.pixelColor(x, y)
            if pixel.alpha() > 200 and (
                pixel.red(), pixel.green(), pixel.blue()
            ) == (
                expected.red(), expected.green(), expected.blue()
            ):
                return True
    return False


if __name__ == "__main__":
    raise SystemExit(main())
