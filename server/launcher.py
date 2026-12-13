"""PyInstaller entry point for the server, Studio and Island."""

import sys

from padserver.__main__ import main


def dispatch(argv, server_main, studio_main):
    arguments = list(argv)
    if "--studio" in arguments:
        arguments.remove("--studio")
        return studio_main(arguments)
    if "--island" in arguments:
        return studio_main(["--island", *[
            argument for argument in arguments if argument != "--island"
        ]])
    return server_main()


if __name__ == "__main__":
    from padstudio.__main__ import main as studio_main
    raise SystemExit(dispatch(sys.argv[1:], main, studio_main))
