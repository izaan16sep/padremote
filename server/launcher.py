"""PyInstaller entry point for the server, Studio and Island."""

import sys

from padserver.__main__ import main


if __name__ == "__main__":
    if "--studio" in sys.argv:
        from padstudio.__main__ import main as studio_main
        raise SystemExit(studio_main())
    if "--island" in sys.argv:
        from padstudio.__main__ import main as island_main
        raise SystemExit(island_main(["--island"]))
    raise SystemExit(main())
