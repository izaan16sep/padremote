from __future__ import annotations

from dataclasses import dataclass
from math import hypot

from ..metrics import (
    ISLAND_OFFSET_ALONG_MAX_DP,
    ISLAND_OFFSET_ALONG_MIN_DP,
    ISLAND_OFFSET_MAX_DP,
    ISLAND_OFFSET_MIN_DP,
    ISLAND_POSITION_SNAP_DP,
)


@dataclass(frozen=True)
class Rect:
    x: int
    y: int
    width: int
    height: int

    @property
    def right(self) -> int:
        return self.x + self.width

    @property
    def bottom(self) -> int:
        return self.y + self.height

    @property
    def area(self) -> int:
        return max(0, self.width) * max(0, self.height)

    def intersection_area(self, other: Rect) -> int:
        width = max(0, min(self.right, other.right) - max(self.x, other.x))
        height = max(0, min(self.bottom, other.bottom) - max(self.y, other.y))
        return width * height


@dataclass(frozen=True)
class Screen:
    name: str
    serial: str
    model: str
    geometry: Rect
    work_area: Rect
    scale: float = 1.0
    primary: bool = False

    @property
    def identity(self) -> dict[str, str]:
        return {"name": self.name, "serial": self.serial, "model": self.model}


@dataclass(frozen=True)
class Placement:
    monitor: str | dict[str, str]
    edge: str
    align: str
    offset_dp: int
    along_dp: int
    shape: str
    size_preset: str


def _size_dimensions(size) -> tuple[int, int]:
    width = getattr(size, "width", None)
    height = getattr(size, "height", None)
    if callable(width):
        width = width()
    if callable(height):
        height = height()
    if width is None or height is None:
        try:
            width, height = size
        except (TypeError, ValueError):
            raise TypeError("size must provide width and height") from None
    if (
        isinstance(width, bool) or isinstance(height, bool)
        or not isinstance(width, (int, float))
        or not isinstance(height, (int, float))
        or width <= 0 or height <= 0
    ):
        raise ValueError("size dimensions must be positive numbers")
    return round(width), round(height)


def screen_for(
    monitor: str | dict[str, str], screens: list[Screen],
) -> Screen:
    if not screens:
        raise ValueError("at least one screen is required")
    if isinstance(monitor, dict):
        for screen in screens:
            if screen.identity == monitor:
                return screen
    elif monitor != "primary":
        raise ValueError("monitor must be 'primary' or a screen identity")
    return next((screen for screen in screens if screen.primary), screens[0])


def _unclamped_rect(
    placement: Placement, screen: Screen, width: int, height: int,
    scale: float,
) -> Rect:
    if placement.edge not in {"top", "right", "bottom", "left"}:
        raise ValueError("edge must be top, right, bottom or left")
    if placement.align not in {"start", "center", "end"}:
        raise ValueError("align must be start, center or end")
    if placement.shape not in {"auto", "pill", "rounded", "notch"}:
        raise ValueError("shape must be auto, pill, rounded or notch")

    bounds = screen.work_area
    along_extent, along_size = (
        (bounds.width, width)
        if placement.edge in {"top", "bottom"}
        else (bounds.height, height)
    )
    if placement.align == "start":
        along = 0
    elif placement.align == "center":
        along = (along_extent - along_size) // 2
    else:
        along = along_extent - along_size
    along += round(placement.along_dp * scale)
    gap = 0 if placement.shape == "notch" else round(
        max(ISLAND_OFFSET_MIN_DP, placement.offset_dp) * scale
    )

    if placement.edge == "top":
        return Rect(bounds.x + along, bounds.y + gap, width, height)
    if placement.edge == "bottom":
        return Rect(
            bounds.x + along, bounds.bottom - gap - height, width, height,
        )
    if placement.edge == "left":
        return Rect(bounds.x + gap, bounds.y + along, width, height)
    return Rect(bounds.right - gap - width, bounds.y + along, width, height)


def compute_rect(
    placement: Placement, screens: list[Screen], size, *,
    scale: float = 1.0, clamp: bool = True,
) -> Rect:
    """Return a placement rectangle in screen coordinates, without Qt imports."""
    if isinstance(scale, bool) or not isinstance(scale, (int, float)) or scale <= 0:
        raise ValueError("scale must be positive")
    screen = screen_for(placement.monitor, screens)
    width, height = _size_dimensions(size)
    rect = _unclamped_rect(placement, screen, width, height, float(scale))
    if not clamp:
        return rect
    bounds = screen.work_area
    max_x = max(bounds.x, bounds.right - width)
    max_y = max(bounds.y, bounds.bottom - height)
    return Rect(
        max(bounds.x, min(rect.x, max_x)),
        max(bounds.y, min(rect.y, max_y)),
        width,
        height,
    )


def visible_fraction(rect: Rect, screens: list[Screen]) -> float:
    if rect.area <= 0:
        return 0.0
    return max(
        (rect.intersection_area(screen.geometry) / rect.area for screen in screens),
        default=0.0,
    )


def snap_placement(
    rect: Rect, screens: list[Screen], current: Placement, *,
    size=None, scale: float = 1.0,     threshold_dp: int = ISLAND_POSITION_SNAP_DP,
) -> Placement:
    """Snap a dragged rectangle to its nearest screen edge and alignment."""
    if not screens:
        raise ValueError("at least one screen is required")
    center_x = rect.x + rect.width / 2
    center_y = rect.y + rect.height / 2

    def screen_distance(screen: Screen) -> float:
        bounds = screen.work_area
        dx = max(bounds.x - center_x, 0, center_x - bounds.right)
        dy = max(bounds.y - center_y, 0, center_y - bounds.bottom)
        return hypot(dx, dy)

    screen = min(screens, key=screen_distance)
    bounds = screen.work_area
    distances = {
        "top": abs(rect.y - bounds.y),
        "right": abs(bounds.right - rect.right),
        "bottom": abs(bounds.bottom - rect.bottom),
        "left": abs(rect.x - bounds.x),
    }
    edge = min(distances, key=distances.get)
    width, height = _size_dimensions(size or rect)
    horizontal = edge in {"top", "bottom"}
    origin = rect.x if horizontal else rect.y
    extent = bounds.width if horizontal else bounds.height
    item_extent = width if horizontal else height
    anchors = {
        "start": 0,
        "center": (extent - item_extent) // 2,
        "end": extent - item_extent,
    }
    threshold = round(threshold_dp * scale)
    near = [
        align for align, anchor in anchors.items()
        if abs(origin - (bounds.x if horizontal else bounds.y) - anchor) <= threshold
    ]
    align = (
        min(near, key=lambda item: abs(
            origin - (bounds.x if horizontal else bounds.y) - anchors[item]
        ))
        if near else current.align
    )
    base = anchors[align]
    along_dp = round(
        (origin - (bounds.x if horizontal else bounds.y) - base) / scale
    )
    if edge in {"top", "bottom"}:
        gap_px = (
            rect.y - bounds.y if edge == "top"
            else bounds.bottom - rect.bottom
        )
    else:
        gap_px = (
            rect.x - bounds.x if edge == "left"
            else bounds.right - rect.right
        )
    offset_dp = round(max(0, gap_px) / scale)
    return Placement(
        monitor=screen.identity,
        edge=edge,
        align=align,
        offset_dp=min(ISLAND_OFFSET_MAX_DP, offset_dp),
        along_dp=max(
            ISLAND_OFFSET_ALONG_MIN_DP,
            min(ISLAND_OFFSET_ALONG_MAX_DP, along_dp),
        ),
        shape=current.shape,
        size_preset=current.size_preset,
    )
