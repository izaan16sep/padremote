from __future__ import annotations

from .base import BaseAdapter, AdapterResult


class WallpaperEngineAdapter(BaseAdapter):
    def control(self, action: str) -> AdapterResult:
        allowed = {"pause", "play", "stop", "mute", "unmute"}
        if action not in allowed:
            return AdapterResult(False, "unknown Wallpaper Engine control")
        result = self.runner.run(["wallpaper64.exe", "-control", action])
        return AdapterResult(result.returncode == 0,
                             "Wallpapers control applied" if result.returncode == 0 else result.stderr)
