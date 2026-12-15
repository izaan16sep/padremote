from __future__ import annotations

import sys


def windows_build_number(platform: str | None = None, version=None) -> int | None:
    if (platform or sys.platform) != "win32":
        return None
    details = version if version is not None else sys.getwindowsversion()
    build = getattr(details, "build", None)
    return build if isinstance(build, int) and not isinstance(build, bool) else None
