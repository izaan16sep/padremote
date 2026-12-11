from __future__ import annotations

from .base import BaseAdapter, AdapterResult


class SeelenAdapter(BaseAdapter):
    def load_resource(self, kind: str, resource: str) -> AdapterResult:
        allowed = {"theme", "widget", "plugin", "icon-pack", "wallpaper"}
        if kind not in allowed or not resource:
            return AdapterResult(False, "invalid Seelen resource")
        result = self.runner.run(["seelen-ui", "resource", "load", kind, resource])
        return AdapterResult(result.returncode == 0,
                             "Seelen resource loaded" if result.returncode == 0 else result.stderr)
