"""PyInstaller entry point for the one-file Windows companion."""

from padserver.__main__ import main


if __name__ == "__main__":
    raise SystemExit(main())
