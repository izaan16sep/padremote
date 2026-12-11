from __future__ import annotations

from .base import BaseAdapter, AdapterResult


class RainmeterAdapter(BaseAdapter):
    def apply_bang(self, bang: str) -> AdapterResult:
        if not bang or not bang.startswith("!"):
            return AdapterResult(False, "invalid Rainmeter bang")
        result = self.runner.run(["Rainmeter.exe", bang])
        return AdapterResult(result.returncode == 0,
                             "Rainmeter bang applied" if result.returncode == 0 else result.stderr)
