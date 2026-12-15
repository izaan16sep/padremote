from __future__ import annotations

import argparse
import sys


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(prog="padstudio")
    parser.add_argument("--studio", action="store_true")
    parser.add_argument("--island", action="store_true")
    parser.add_argument("--headless", action="store_true")
    parser.add_argument("--page", choices=(
        "home", "phone", "island", "looks", "widgets",
        "wallpapers", "tools", "scenes", "settings",
    ))
    parser.add_argument("--selftest", action="store_true")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    if args.headless:
        return 0
    if args.selftest:
        from .review.selftest import run_selftest

        return 0 if run_selftest() else 1
    from padserver import config
    from .core.single_instance import SingleInstance
    lock_name = "padstudio-island.lock" if args.island else "padstudio.lock"
    guard = SingleInstance(config.DATA_DIR / lock_name)
    if not guard.acquire():
        if not args.island:
            from .winapi.windowstyle import raise_existing_studio

            raise_existing_studio()
        return 0
    try:
        from .ui.app import run
    except ImportError as exc:
        print(f"padstudio UI unavailable: {exc}", file=sys.stderr)
        guard.release()
        return 2
    try:
        return run(island=args.island, page=args.page)
    finally:
        guard.release()


if __name__ == "__main__":
    raise SystemExit(main())
