from __future__ import annotations


class ClipboardHistory:
    def __init__(self, enabled: bool = False, max_items: int = 25,
                 max_chars: int = 2000) -> None:
        self.enabled = enabled
        self.max_items = max_items
        self.max_chars = max_chars
        self.items: list[str] = []

    def add(self, text: str) -> bool:
        if not self.enabled or not isinstance(text, str):
            return False
        clean = text[:self.max_chars]
        if not clean:
            return False
        if clean in self.items:
            self.items.remove(clean)
        self.items.insert(0, clean)
        del self.items[self.max_items:]
        return True

    def clear(self) -> None:
        self.items.clear()
