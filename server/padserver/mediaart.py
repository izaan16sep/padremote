"""Album art -> a small base64 JPEG for the `now` message (Section 4.2, M8).

Pillow is optional like every other Windows-side package: without it the art is simply
left out and the Now tab shows its placeholder. The image is never trusted to have any
particular format; anything Pillow cannot open is dropped.
"""

from __future__ import annotations

import base64
import io
import logging
from typing import Any

log = logging.getLogger(__name__)


def load_image() -> Any:
    """Pillow's Image module, or None. Never raises."""
    try:
        from PIL import Image
    except ImportError:
        return None
    except Exception:  # a broken install must not stop the server either
        log.debug("could not import Pillow", exc_info=True)
        return None
    return Image


def encode_jpeg(
    raw: bytes,
    max_bytes: int,
    max_px: int,
    image_module: Any = ...,
) -> str | None:
    """A base64 JPEG no larger than [max_bytes], or None if it cannot be done."""
    image = load_image() if image_module is ... else image_module
    if image is None or not raw:
        return None

    try:
        picture = image.open(io.BytesIO(raw)).convert("RGB")
    except Exception:
        log.debug("album art could not be opened", exc_info=True)
        return None

    for side in (max_px, max_px // 2, max_px // 4):
        try:
            scaled = picture.copy()
            scaled.thumbnail((side, side))
        except Exception:
            log.debug("album art could not be resized", exc_info=True)
            return None
        for quality in (85, 75, 65, 55, 45):
            out = io.BytesIO()
            try:
                scaled.save(out, "JPEG", quality=quality, optimize=True)
            except Exception:
                log.debug("album art could not be encoded", exc_info=True)
                return None
            if out.tell() <= max_bytes:
                return base64.b64encode(out.getvalue()).decode("ascii")
    return None
