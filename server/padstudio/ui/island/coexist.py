from __future__ import annotations

from ..metrics import ISLAND_COEXIST_GROW_DP, ISLAND_COEXIST_MAX_HEIGHT_DP
from .placement import Rect


def conflicting_executables(
    windows,
    compact_rect: Rect,
    ignored=(),
    *,
    scale: float = 1.0,
    current_pid: int | None = None,
) -> tuple[str, ...]:
    grow = round(ISLAND_COEXIST_GROW_DP * scale)
    target = Rect(
        compact_rect.x - grow,
        compact_rect.y - grow,
        compact_rect.width + 2 * grow,
        compact_rect.height + 2 * grow,
    )
    ignored_names = {
        name.casefold() for name in ignored if isinstance(name, str)
    }
    matches = []
    seen = set()
    for window in windows:
        executable = getattr(window, "executable", None)
        if (
            not isinstance(executable, str)
            or not executable
            or getattr(window, "process_id", None) == current_pid
            or not getattr(window, "topmost", False)
            or getattr(window, "captioned", True)
            or getattr(window, "owned", True)
            or (
                getattr(window, "tool_window", False)
                and not getattr(window, "app_window", False)
            )
            or getattr(window, "rect", Rect(0, 0, 0, 0)).height
            > round(ISLAND_COEXIST_MAX_HEIGHT_DP * scale)
            or getattr(window, "rect", Rect(0, 0, 0, 0)).intersection_area(target) <= 0
        ):
            continue
        folded = executable.casefold()
        if folded in ignored_names or folded in seen:
            continue
        matches.append(executable)
        seen.add(folded)
    return tuple(matches)


def conflict_message(executable: str) -> str:
    return f"Another island-style app ({executable}) overlaps this spot."
