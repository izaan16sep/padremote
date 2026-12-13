from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Shape:
    small: int
    medium: int
    large: int
    island: int


def radius_for(roundness: float, name: str) -> int:
    value = max(0.0, min(1.0, float(roundness)))
    if name == "small":
        return round(2 + 8 * value)
    if name == "medium":
        return round(4 + 9 * value)
    if name == "large":
        return round(6 + 9 * value)
    if name == "island":
        return round(10 + 20 * value)
    raise KeyError(name)


def roundness_to_shape(roundness: float) -> Shape:
    return Shape(
        small=radius_for(roundness, "small"),
        medium=radius_for(roundness, "medium"),
        large=radius_for(roundness, "large"),
        island=radius_for(roundness, "island"),
    )
