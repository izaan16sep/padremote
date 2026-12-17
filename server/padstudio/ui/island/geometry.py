from __future__ import annotations

from dataclasses import dataclass

from ..metrics import (
    ISLAND_BAR_PEEK_SIZE,
    ISLAND_COMPACT_SIZE,
    ISLAND_COMPACT_WIDTH,
    ISLAND_EXPANDED_MARGINS,
    ISLAND_EXPANDED_WIDTH,
    ISLAND_MINIMAL_SIZE,
    ISLAND_PAGE_HEIGHTS,
    ISLAND_PEEK_SIZE,
    ISLAND_PERCENT_SCALE,
    ISLAND_TAB_GAP,
    ISLAND_TAB_HEIGHT,
)
from .state import IslandState
from .styles import style_for


@dataclass(frozen=True)
class IslandSize:
    width: int
    height: int


SIZE_TABLE = {
    IslandState.MINIMAL: IslandSize(*ISLAND_MINIMAL_SIZE),
    IslandState.COMPACT: IslandSize(*ISLAND_COMPACT_SIZE),
    IslandState.PEEK: IslandSize(*ISLAND_PEEK_SIZE),
}


def _scaled(value: int, scale: int) -> int:
    if isinstance(scale, bool) or not 75 <= scale <= 150:
        raise ValueError("Island scale must be between 75 and 150 percent.")
    return max(1, round(value * scale / ISLAND_PERCENT_SCALE))


def island_size(
    state: IslandState,
    *,
    scale: int = 100,
    module: str = "phone",
    compact_width: int | None = None,
    style_id: str = "float",
    peek_kind: str | None = None,
) -> IslandSize:
    if state is IslandState.HIDDEN:
        return IslandSize(0, 0)
    if state is IslandState.EXPANDED:
        page_height = ISLAND_PAGE_HEIGHTS.get(module, ISLAND_PAGE_HEIGHTS["phone"])
        height = (
            ISLAND_EXPANDED_MARGINS[0]
            + page_height
            + ISLAND_TAB_GAP
            + ISLAND_TAB_HEIGHT
            + ISLAND_EXPANDED_MARGINS[1]
        )
        return IslandSize(
            _scaled(ISLAND_EXPANDED_WIDTH, scale),
            _scaled(height, scale),
        )
    if state is IslandState.PEEK and peek_kind == "bar":
        spec = style_for(style_id)
        height = max(ISLAND_BAR_PEEK_SIZE[1], spec.bar_height_dp + 32)
        return IslandSize(
            _scaled(ISLAND_BAR_PEEK_SIZE[0], scale),
            _scaled(height, scale),
        )
    size = SIZE_TABLE[state]
    width = size.width
    if state is IslandState.COMPACT and compact_width is not None:
        width = max(
            ISLAND_COMPACT_WIDTH[0],
            min(ISLAND_COMPACT_WIDTH[1], compact_width),
        )
    return IslandSize(_scaled(width, scale), _scaled(size.height, scale))
