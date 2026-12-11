from __future__ import annotations

from .base import BaseAdapter, AdapterResult


class LivelyAdapter(BaseAdapter):
    def play(self) -> AdapterResult:
        result = self.runner.run(["livelycu.exe", "app", "--play"])
        return AdapterResult(result.returncode == 0,
                             "Lively play applied" if result.returncode == 0 else result.stderr)

    def set_wallpaper(self, path: str) -> AdapterResult:
        if not path:
            return AdapterResult(False, "wallpaper path is required")
        result = self.runner.run(["livelycu.exe", "setwp", "--file", path])
        return AdapterResult(result.returncode == 0,
                             "Lively wallpaper applied" if result.returncode == 0 else result.stderr)
