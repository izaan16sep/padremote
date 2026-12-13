from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from PIL import Image
from padstudio.review.render import render_review
from padstudio.review.selftest import run_selftest
from padstudio.review.sheets import write_contact_sheet
from padstudio.review.swatches import make_swatches
from PySide6.QtWidgets import (
    QApplication, QVBoxLayout, QWidget,
)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Offscreen PadRemote UI review harness")
    parser.add_argument("--scales", nargs="+", type=float, default=[1.0, 1.25, 1.5])
    parser.add_argument(
        "--only", choices=["studio", "island", "looks", "kit", "swatches"]
    )
    parser.add_argument("--out", type=Path, required=False, default=Path("ui-review"))
    parser.add_argument("--report-only", action="store_true")
    parser.add_argument("--selftest", action="store_true")
    parser.add_argument("--worker-scale", type=float, help=argparse.SUPPRESS)
    args = parser.parse_args(argv)
    if args.selftest:
        passed = run_selftest()
        print("Review harness self-tests passed." if passed else "Review harness self-test failed.")
        return 0 if passed else 1
    args.out.mkdir(parents=True, exist_ok=True)
    if args.only == "swatches":
        make_swatches().save(args.out / "swatches.png", optimize=True)
        report = {"checks": {}, "images": [str(args.out / "swatches.png")]}
    elif args.only == "kit":
        app = QApplication.instance() or QApplication([])
        window = _build_kit_gallery()
        window.show()
        app.processEvents()
        report = {"checks": {}, "images": [], "scales": args.scales}
        image_path = args.out / "kit.png"
        from PySide6.QtGui import QImage
        data = window.grab().toImage()
        data.save(str(image_path), "PNG")
        report["images"].append(str(image_path))
    elif args.worker_scale is not None:
        report = render_review(args.out, [args.worker_scale], args.only)
    else:
        report = _render_scales(args)
    if args.worker_scale is None:
        report["selftest"] = "passed" if run_selftest() else "failed"
        if args.only is None:
            swatches_path = args.out / "swatches.png"
            make_swatches().save(swatches_path, optimize=True)
            report.setdefault("images", []).append(str(swatches_path))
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
    return 0 if args.report_only or not failures and not report.get("worker_errors") else 1


def _render_scales(args: argparse.Namespace) -> dict:
    report: dict = {"checks": {}, "scales": args.scales, "images": []}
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
            completed = subprocess.run(
                command, capture_output=True, text=True, env=environment,
                check=False,
            )
            worker_report_path = worker_output / "report.json"
            if not worker_report_path.exists():
                raise RuntimeError(
                    f"UI review worker failed at scale {scale:g}: "
                    f"{completed.stderr or completed.stdout}"
                )
            worker_report = json.loads(
                worker_report_path.read_text(encoding="utf-8")
            )
            if completed.returncode and not args.report_only:
                report.setdefault("worker_errors", []).append({
                    "scale": scale,
                    "returncode": completed.returncode,
                    "stderr": completed.stderr,
                })
            report["checks"].update(worker_report.get("checks", {}))
            for image_path in worker_report.get("images", []):
                image = Image.open(image_path).convert("RGBA")
                output_path = args.out / (
                    f"{Path(image_path).stem}_{scale:g}x.png"
                )
                write_contact_sheet(
                    [(f"{Path(image_path).stem.title()} · scale {scale:g}", image)],
                    output_path,
                )
                report["images"].append(str(output_path))
    return report


def _build_kit_gallery() -> QWidget:
    from padstudio.ui.kit.button import Button
    from padstudio.ui.kit.card import Card
    from padstudio.ui.kit.empty_state import EmptyState
    from padstudio.ui.kit.nav_item import NavItem
    from padstudio.ui.kit.page_header import PageHeader
    from padstudio.ui.kit.pill import Pill
    from padstudio.ui.kit.segmented import SegmentedControl
    from padstudio.ui.kit.settings_row import SettingsRow
    from padstudio.ui.kit.slider import Slider
    from padstudio.ui.kit.swatch_row import SwatchRow
    from padstudio.ui.kit.toggle import Toggle
    from padstudio.ui.kit.toast import Toast

    window = QWidget()
    window.setWindowTitle("PadRemote kit gallery")
    window.resize(900, 600)
    layout = QVBoxLayout(window)
    layout.addWidget(PageHeader("Kit gallery", "Midnight and Paper preview"))
    connection_pill = Pill("Phone connected")
    connection_pill.set_status("connected")
    layout.addWidget(connection_pill)
    row = SettingsRow("Segmented", "Normal, hover and disabled states")
    row.layout().addWidget(SegmentedControl(["Solid", "Glass", "Acrylic"]))
    layout.addWidget(row)
    layout.addWidget(SwatchRow(["#f0c264", "#7fb8f5", "#6fd6a8", "#f19ab5"]))
    layout.addWidget(Slider())
    layout.addWidget(Toggle("Reduced motion"))
    layout.addWidget(Button("Primary", "primary"))
    layout.addWidget(NavItem("Home", "house"))
    layout.addWidget(Card())
    layout.addWidget(EmptyState("Nothing here", "This is a demo empty state"))
    layout.addWidget(Toast("Look changed"))
    return window


if __name__ == "__main__":
    raise SystemExit(main())
