from __future__ import annotations

import hashlib
from io import BytesIO
from dataclasses import dataclass
from pathlib import Path


_IMAGE_SUFFIXES = {".bmp", ".jpeg", ".jpg", ".png"}


@dataclass(frozen=True)
class Wallpaper:
    id: str
    name: str
    path: Path


class WallpaperLibrary:
    def __init__(self, directory: Path) -> None:
        self.directory = directory

    def list(self) -> list[Wallpaper]:
        try:
            files = sorted(
                (
                    path for path in self.directory.iterdir()
                    if path.is_file()
                    and not path.is_symlink()
                    and path.suffix.lower() in _IMAGE_SUFFIXES
                ),
                key=lambda path: path.name.casefold(),
            )
        except OSError:
            return []
        wallpapers = []
        for path in files[:100]:
            digest = hashlib.sha256(path.name.encode("utf-8")).hexdigest()[:16]
            wallpapers.append(Wallpaper(digest, path.stem[:64], path))
        return wallpapers

    def find(self, wallpaper_id: str) -> Wallpaper | None:
        return next(
            (item for item in self.list() if item.id == wallpaper_id),
            None,
        )

    def adjacent(self, current_id: str | None, direction: int) -> Wallpaper | None:
        wallpapers = self.list()
        if not wallpapers or direction not in {-1, 1}:
            return None
        current = next(
            (index for index, item in enumerate(wallpapers) if item.id == current_id),
            None,
        )
        index = 0 if current is None and direction > 0 else (
            len(wallpapers) - 1 if current is None else current + direction
        )
        return wallpapers[index % len(wallpapers)]


def jpeg_thumbnail(path: Path, max_bytes: int) -> bytes | None:
    if max_bytes <= 0 or path.stat().st_size > 20 * 1024 * 1024:
        return None
    try:
        from PIL import Image
    except ImportError:
        return None
    try:
        image = Image.open(path)
        image.thumbnail((256, 256))
        if image.mode != "RGB":
            image = image.convert("RGB")
        while image.width > 0 and image.height > 0:
            for quality in (85, 70, 55, 40):
                output = BytesIO()
                image.save(output, format="JPEG", quality=quality, optimize=True)
                result = output.getvalue()
                if len(result) <= max_bytes:
                    return result
            width = max(1, int(image.width * 0.75))
            height = max(1, int(image.height * 0.75))
            if (width, height) == image.size:
                return None
            image = image.resize((width, height), Image.Resampling.LANCZOS)
        return None
    except (OSError, ValueError):
        return None
