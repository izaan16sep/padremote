from __future__ import annotations

import argparse
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

from PIL import Image
from playwright.sync_api import sync_playwright


STYLE_IDS = (
    "notch", "float", "twin", "cards", "fluent",
    "neon", "paper", "pastel", "terminal", "line",
)
STATES = (
    ("Resting", "resting"),
    ("Volume", "volume"),
    ("Brightness", "brightness"),
    ("Open", "open"),
)


def _compare(reference: Path, preview: Path, output: Path) -> None:
    left = Image.open(reference).convert("RGB")
    right = Image.open(preview).convert("RGB")
    margin = 12
    canvas = Image.new(
        "RGB",
        (
            left.width + right.width + margin * 3,
            max(left.height, right.height) + margin * 2,
        ),
        "#f2f4f8",
    )
    canvas.paste(left, (margin, margin))
    canvas.paste(right, (left.width + margin * 2, margin))
    canvas.save(output, format="PNG")


def main(argv: list[str] | None = None) -> int:
    repository = Path(__file__).resolve().parents[2]
    parser = argparse.ArgumentParser(
        description="Capture the Island reference and C35 comparison matrix",
    )
    parser.add_argument(
        "--out",
        type=Path,
        default=repository / "docs" / "redesign" / "reference",
    )
    parser.add_argument(
        "--compare-out",
        type=Path,
        default=repository / "docs" / "redesign" / "review" / "M33.4",
    )
    args = parser.parse_args(argv)
    source = repository / "docs" / "redesign" / "island-styles-preview.html"
    if not source.is_file():
        raise FileNotFoundError(f"Island reference is missing: {source}")

    args.out.mkdir(parents=True, exist_ok=True)
    args.compare_out.mkdir(parents=True, exist_ok=True)
    environment = os.environ.copy()
    environment["QT_QPA_PLATFORM"] = "offscreen"
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(headless=True)
        page = browser.new_page(
            viewport={"width": 1000, "height": 1200},
            device_scale_factor=1,
            color_scheme="dark",
        )
        page.goto(source.as_uri(), wait_until="networkidle")
        page.screenshot(
            path=str(args.out / "reference_full.png"),
            full_page=True,
        )
        with TemporaryDirectory(prefix="padremote-c35-") as temporary:
            for style_id in STYLE_IDS:
                page.locator(f'.sc[data-k="{style_id}"]').click()
                for reference_state, state_id in STATES:
                    page.locator(
                        f'[data-s="{reference_state}"]',
                    ).click()
                    page.wait_for_timeout(50)
                    reference = args.out / f"ref_{style_id}_{state_id}.png"
                    preview = Path(temporary) / f"{style_id}_{state_id}.png"
                    comparison = (
                        args.compare_out
                        / f"compare_{style_id}_{state_id}.png"
                    )
                    page.locator(".stage").screenshot(path=str(reference))
                    result = subprocess.run(
                        [
                            sys.executable,
                            "-m",
                            "padstudio",
                            "--snapshot",
                            "island-preview",
                            "--island-style",
                            style_id,
                            "--preview-state",
                            state_id,
                            "--out",
                            str(preview),
                        ],
                        cwd=repository / "server",
                        env=environment,
                        check=False,
                        capture_output=True,
                        text=True,
                    )
                    if result.returncode:
                        raise RuntimeError(
                            f"Island preview capture failed for "
                            f"{style_id}/{state_id}: "
                            f"{result.stderr.strip() or result.stdout.strip()}"
                        )
                    _compare(reference, preview, comparison)
        browser.close()
    print(
        f"Captured {len(STYLE_IDS) * len(STATES)} C35 comparisons in "
        f"{args.compare_out.resolve()} (references: {args.out.resolve()})"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
