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
    elif args.only in {"looks", "kit"}:
        parser.error(f"{args.only} review pages are added in a later redesign milestone")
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


if __name__ == "__main__":
    raise SystemExit(main())
