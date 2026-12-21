from __future__ import annotations


class ClipboardHistory:
    """Memory-only text history (R25, R43); nothing here touches disk."""

    def __init__(
        self,
        enabled: bool = False,
        max_items: int = 25,
        max_chars: int = 2000,
        preview_chars: int = 80,
    ) -> None:
        self.enabled = enabled
        self.max_items = max(1, int(max_items))
        self.max_chars = max(1, int(max_chars))
        self.preview_chars = max(1, int(preview_chars))
        self.items: list[str] = []
        self.pinned: list[str] = []

    def add(self, text: object, *, excluded: bool = False) -> bool:
        if not self.enabled or excluded or not isinstance(text, str):
            return False
        clean = text[:self.max_chars]
        if not clean:
            return False
        if clean in self.items:
            self.items.remove(clean)
        if clean in self.pinned:
            self.pinned.remove(clean)
            self.pinned.insert(0, clean)
            self.items.insert(0, clean)
        else:
            first_unpinned = len(self.pinned)
            self.items.insert(min(first_unpinned, len(self.items)), clean)
        self._trim()
        return True

    def pin(self, text: str) -> bool:
        if text not in self.items:
            return False
        self.items.remove(text)
        if text in self.pinned:
            self.pinned.remove(text)
        self.pinned.insert(0, text)
        self.items.insert(0, text)
        return True

    def unpin(self, text: str) -> bool:
        if text not in self.pinned:
            return False
        self.pinned.remove(text)
        self.items.remove(text)
        first_unpinned = len(self.pinned)
        self.items.insert(min(first_unpinned, len(self.items)), text)
        self._trim()
        return True

    def is_pinned(self, text: str) -> bool:
        return text in self.pinned

    def preview(self, text: str) -> str:
        clean = " ".join(str(text).split())
        if len(clean) <= self.preview_chars:
            return clean
        if self.preview_chars == 1:
            return "…"
        return clean[: self.preview_chars - 1] + "…"

    def clear(self) -> None:
        self.items.clear()
        self.pinned.clear()

    def _trim(self) -> None:
        while len(self.items) > self.max_items:
            for index in range(len(self.items) - 1, -1, -1):
                if self.items[index] not in self.pinned:
                    del self.items[index]
                    break
            else:
                break
