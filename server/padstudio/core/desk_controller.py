from __future__ import annotations

from concurrent.futures import Future, ThreadPoolExecutor
from typing import Callable


class DeskController:
    def __init__(self, executor: Callable[[dict], tuple[bool, str]] | None = None) -> None:
        self.executor = executor
        self.pool = ThreadPoolExecutor(
            max_workers=1,
            thread_name_prefix="padstudio-desk",
        )

    def submit(self, message: dict) -> Future:
        if self.executor is None:
            return self.pool.submit(lambda: (False, "Desktop action unavailable"))
        return self.pool.submit(self.executor, dict(message))

    def shutdown(self) -> None:
        self.pool.shutdown(wait=True, cancel_futures=True)
