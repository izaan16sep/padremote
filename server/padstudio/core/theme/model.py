from __future__ import annotations

from dataclasses import dataclass
from typing import Mapping


@dataclass(frozen=True)
class Overrides:
    accent: str | None = None
    material: str | None = None
    roundness: float | None = None


@dataclass(frozen=True)
class Look:
    id: str
    name: str
    description: str
    mode: str


@dataclass(frozen=True)
class Issue:
    role: str
    rule: str
    before: str
    after: str


@dataclass(frozen=True)
class ThemeType:
    text_family: str
    scale: float


@dataclass(frozen=True)
class ThemeMotion:
    scale: float


@dataclass(frozen=True)
class ThemeThumb:
    backdrop: tuple[str, str]
    pill: str
    tile: str


@dataclass(frozen=True)
class Theme:
    id: str
    name: str
    mode: str
    high_contrast: bool
    colors: Mapping[str, str]
    material: str
    glass_opacity: float
    blur: float
    noise: float
    roundness: float
    shape: object
    type: ThemeType
    motion: ThemeMotion
    density: str
    accent_source: str
    thumb: ThemeThumb


@dataclass(frozen=True)
class ValidationResult:
    theme: Theme
    issues: tuple[Issue, ...]
    rejected: bool
    message: str
