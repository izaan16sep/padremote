from __future__ import annotations

from dataclasses import dataclass
from typing import Literal


Resting = Literal["pill", "pods", "bar", "text"]
BarKind = Literal["solid", "segments", "line", "glow", "blocks", "thin"]
IconKind = Literal["plain", "chip"]
TypeKind = Literal["system", "mono", "serif"]
OutlineKind = Literal["none", "thin", "glow"]


@dataclass(frozen=True)
class IslandStyleSpec:
    """K14: one pure, immutable description of an Island style."""

    id: str
    name_key: str
    summary_key: str
    joined_edge: bool
    shape: str
    radius_scale: float
    resting: Resting
    bar: BarKind
    bar_height_dp: int
    icon: IconKind
    type: TypeKind
    text_case: str
    outline: OutlineKind
    shadow: bool
    density: str
    suggested_look: str


STYLES: tuple[IslandStyleSpec, ...] = (
    IslandStyleSpec(
        "notch", "island_style_notch", "island_style_notch_description",
        True, "notch", 22.0, "bar", "solid", 4, "plain", "system",
        "normal", "none", False, "normal", "contrast",
    ),
    IslandStyleSpec(
        "float", "island_style_float", "island_style_float_description",
        False, "pill", 999.0, "pill", "solid", 4, "plain", "system",
        "normal", "none", False, "normal", "midnight",
    ),
    IslandStyleSpec(
        "twin", "island_style_twin", "island_style_twin_description",
        False, "pill", 999.0, "pods", "solid", 4, "plain", "system",
        "normal", "none", False, "normal", "aurora",
    ),
    IslandStyleSpec(
        "cards", "island_style_cards", "island_style_cards_description",
        False, "rect", 6.0, "bar", "segments", 10, "chip", "system",
        "normal", "none", True, "normal", "frost",
    ),
    IslandStyleSpec(
        "fluent", "island_style_fluent", "island_style_fluent_description",
        False, "rounded", 8.0, "bar", "thin", 3, "chip", "system",
        "normal", "thin", False, "normal", "aurora",
    ),
    IslandStyleSpec(
        "neon", "island_style_neon", "island_style_neon_description",
        False, "rounded", 14.0, "bar", "glow", 4, "plain", "system",
        "normal", "glow", False, "normal", "terminal",
    ),
    IslandStyleSpec(
        "paper", "island_style_paper", "island_style_paper_description",
        False, "rounded", 18.0, "bar", "thin", 3, "plain", "serif",
        "normal", "none", True, "comfortable", "paper",
    ),
    IslandStyleSpec(
        "pastel", "island_style_pastel", "island_style_pastel_description",
        False, "rounded", 30.0, "pill", "solid", 10, "plain", "system",
        "normal", "none", True, "normal", "frost",
    ),
    IslandStyleSpec(
        "terminal", "island_style_terminal", "island_style_terminal_description",
        False, "rect", 2.0, "bar", "blocks", 10, "plain", "mono",
        "upper", "thin", False, "compact", "terminal",
    ),
    IslandStyleSpec(
        "line", "island_style_line", "island_style_line_description",
        False, "bare", 0.0, "text", "line", 2, "plain", "system",
        "normal", "none", False, "compact", "midnight",
    ),
)

STYLE_IDS: tuple[str, ...] = tuple(spec.id for spec in STYLES)
_BY_ID = {spec.id: spec for spec in STYLES}


def style_for(style_id: object) -> IslandStyleSpec:
    """Return a style spec; unknown or malformed ids fall back to Float."""
    if isinstance(style_id, str):
        spec = _BY_ID.get(style_id)
        if spec is not None:
            return spec
    return _BY_ID["float"]


def style_font_family(spec: IslandStyleSpec) -> str | None:
    if spec.type == "mono":
        return "Consolas"
    if spec.type == "serif":
        return "Georgia"
    return None


def style_label(value: str, spec: IslandStyleSpec) -> str:
    if spec.text_case == "upper":
        return value.upper()
    if spec.text_case == "lower":
        return value.lower()
    return value


def style_density_margin(spec: IslandStyleSpec, normal: int) -> int:
    if spec.density == "compact":
        return max(4, round(normal * 0.7))
    if spec.density == "comfortable":
        return round(normal * 1.15)
    return normal


def shape_for(spec: IslandStyleSpec, shape_override: object = "auto") -> str:
    if shape_override in {"pill", "rounded", "notch"}:
        return str(shape_override)
    return spec.shape


def style_radius(
    spec: IslandStyleSpec,
    state_value: str,
    width: float,
    height: float,
    *,
    scale: int = 100,
    theme_island_radius: float = 18.0,
    theme_large_radius: float = 15.0,
    theme_medium_radius: float = 10.0,
    shape_override: str = "auto",
) -> float:
    """The corner radius shared by the Island, its preview and the harness."""
    del theme_large_radius
    override = (
        shape_override
        if shape_override in {"pill", "rounded", "notch"}
        else "auto"
    )
    if spec.id == "float" and override == "auto":
        if state_value in {"minimal", "compact"}:
            return min(width, height) / 2.0
        return float(theme_island_radius)
    try:
        factor = max(75, min(150, int(scale))) / 100.0
    except (TypeError, ValueError):
        factor = 1.0
    shape = shape_for(spec, override)
    if shape == "bare":
        return 0.0
    if shape == "pill":
        return min(width, height) / 2.0
    if override == "rounded":
        return min(
            float(theme_medium_radius) * factor,
            min(width, height) / 2.0,
        )
    if shape == "notch":
        base = 22.0 if spec.shape != "notch" else max(22.0, spec.radius_scale)
    elif shape == "auto":
        base = float(theme_island_radius)
    else:
        base = spec.radius_scale
        if override != "auto" and spec.id in {"line"}:
            base = float(theme_island_radius)
    radius = float(base) * factor
    return max(0.0, min(radius, min(width, height) / 2.0))


def bar_fill_segments(value: int) -> int:
    value = max(0, min(100, int(value)))
    return sum(1 for index in range(10) if index < value / 10.0)


def bar_fill_blocks(value: int) -> int:
    clamped = max(0, min(100, int(value)))
    return max(0, min(10, (clamped + 5) // 10))


def bar_blocks_text(value: int) -> str:
    filled = bar_fill_blocks(value)
    return "[" + "#" * filled + "-" * (10 - filled) + "]"
