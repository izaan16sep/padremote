from __future__ import annotations

import os
import sys
from pathlib import Path


def open_path(path: str) -> bool:
    if sys.platform != "win32" or not isinstance(path, str) or not path:
        return False
    target = Path(path)
    if not (target.is_file() or target.is_dir()):
        return False
    startfile = getattr(os, "startfile", None)
    if startfile is None:
        return False
    try:
        startfile(str(target))
    except OSError:
        return False
    return True
