"""CPU / RAM / GPU usage for the PC tab (Section 4.2 `stats`, M6).

Every package is optional: without `psutil` the CPU and RAM tiles show "--" on the phone
(null), without `nvidia-ml-py` (module `pynvml`) or an NVIDIA GPU the GPU tile does the
same. The server still starts and `describe_support()` says in plain words what is
missing. Sampling never blocks: psutil's `cpu_percent(interval=None)` compares with the
previous call, so the very first value is thrown away by `prime()`.
"""

from __future__ import annotations

import logging
from typing import Any

log = logging.getLogger(__name__)


def _import(name: str) -> Any:
    """Import an optional package, or return None. Never raises."""
    try:
        return __import__(name)
    except ImportError:
        return None
    except Exception:  # a broken install must not stop the server either
        log.debug("could not import %s", name, exc_info=True)
        return None


def _percent(value: object) -> int | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    if value != value:  # NaN
        return None
    return max(0, min(100, int(round(value))))


class StatsProvider:
    def __init__(self, psutil_module: Any = ..., nvml_module: Any = ...) -> None:
        # `...` means "go and look for the real package"; tests pass fakes or None.
        self._psutil = _import("psutil") if psutil_module is ... else psutil_module
        self._nvml = _import("pynvml") if nvml_module is ... else nvml_module
        self._nvml_handle: Any = None
        self._nvml_ready = False
        self._nvml_failed = False
        self._primed = False

    # --- what is available ---
    def describe_support(self) -> list[str]:
        """Plain-words lines for the console banner and the tray window."""
        lines: list[str] = []
        if self._psutil is None:
            lines.append(
                "CPU and RAM tiles need the 'psutil' package (pip install psutil); "
                "they will show -- until it is installed"
            )
        if self._nvml is None:
            lines.append(
                "GPU tile needs the 'nvidia-ml-py' package and an NVIDIA graphics card; "
                "it will show -- without them"
            )
        return lines

    # --- sampling ---
    def prime(self) -> None:
        """Take the throw-away first CPU reading so later ones are real."""
        if self._psutil is None or self._primed:
            return
        try:
            self._psutil.cpu_percent(interval=None)
        except Exception:
            log.debug("psutil cpu prime failed", exc_info=True)
        self._primed = True

    def sample(self) -> dict:
        """One `stats` message body: cpu, gpu (None if unknown), ram, as whole percents."""
        self.prime()
        return {"t": "stats", "cpu": self._cpu(), "gpu": self._gpu(), "ram": self._ram()}

    def _cpu(self) -> int | None:
        if self._psutil is None:
            return None
        try:
            return _percent(self._psutil.cpu_percent(interval=None))
        except Exception:
            log.debug("cpu sample failed", exc_info=True)
            return None

    def _ram(self) -> int | None:
        if self._psutil is None:
            return None
        try:
            return _percent(self._psutil.virtual_memory().percent)
        except Exception:
            log.debug("ram sample failed", exc_info=True)
            return None

    def _gpu(self) -> int | None:
        if self._nvml is None or self._nvml_failed:
            return None
        try:
            if not self._nvml_ready:
                self._nvml.nvmlInit()
                self._nvml_handle = self._nvml.nvmlDeviceGetHandleByIndex(0)
                self._nvml_ready = True
            return _percent(self._nvml.nvmlDeviceGetUtilizationRates(self._nvml_handle).gpu)
        except Exception:
            # No NVIDIA card or driver: stop asking, the tile stays "--".
            log.info("GPU usage is not available (no NVIDIA GPU or driver)")
            self._nvml_failed = True
            return None

    def close(self) -> None:
        if self._nvml_ready and self._nvml is not None:
            try:
                self._nvml.nvmlShutdown()
            except Exception:
                log.debug("nvml shutdown failed", exc_info=True)
        self._nvml_ready = False
