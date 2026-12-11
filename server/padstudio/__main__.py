from __future__ import annotations

import argparse
import sys


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="padstudio")
    parser.add_argument("--island", action="store_true")
    parser.add_argument("--headless", action="store_true")
    args = parser.parse_args(argv)
    if args.headless:
        return 0
    from padserver import config
    from .core.single_instance import SingleInstance
    lock_name = "padstudio-island.lock" if args.island else "padstudio.lock"
    guard = SingleInstance(config.DATA_DIR / lock_name)
    if not guard.acquire():
        return 0
    try:
        from .ui.app import run
    except ImportError as exc:
        print(f"padstudio UI unavailable: {exc}", file=sys.stderr)
        guard.release()
        return 2
    try:
        return run(island=args.island)
    finally:
        guard.release()


if __name__ == "__main__":
    raise SystemExit(main())
