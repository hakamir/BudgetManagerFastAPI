import io
import os
import re
import uuid
import warnings
from pathlib import Path
from typing import BinaryIO

from fastapi import HTTPException, status
from PIL import Image, ImageOps, UnidentifiedImageError

AVATAR_DIR = Path("/app/data/avatars")
AVATAR_URL_PREFIX = "/avatars"
AVATAR_SIZE = (256, 256)
ALLOWED_FORMATS = ["JPEG", "PNG", "WEBP", "GIF", "BMP"]  # HEIC => pillow-heif
_FILENAME_RE = re.compile(r"^[0-9a-f]{8}-(?:[0-9a-f]{4}-){3}[0-9a-f]{12}\.webp$")

# The frontend sends an already cropped square (<= 512px, a few hundred KB at most).
# Anything far beyond that is either a bug or someone bypassing the UI.
MAX_UPLOAD_BYTES = 2 * 1024 * 1024
MAX_SIDE = 2048
MIN_SIDE = 128
SQUARE_TOLERANCE = 1  # px

# Pillow raises DecompressionBombError above 2x this value and warns above 1x
Image.MAX_IMAGE_PIXELS = MAX_SIDE * MAX_SIDE


def _bad_request(detail: str, code: int = status.HTTP_400_BAD_REQUEST):
    return HTTPException(code, detail)


def read_limited(file: BinaryIO) -> bytes:
    data = file.read(MAX_UPLOAD_BYTES + 1)
    if len(data) > MAX_UPLOAD_BYTES:
        raise _bad_request("Image too large (2 MB max)", status.HTTP_413_REQUEST_ENTITY_TOO_LARGE)
    if not data:
        raise _bad_request("Empty file")
    return data


def process_avatar(data: bytes) -> bytes:
    """Validate a client-cropped square image, then re-encode it as a 256x256 WebP (q85, no metadata).

    The backend never crops: framing is the user's decision, made in the browser.
    A non-square image means a bug or a bypassed UI, so it is rejected instead of silently cropped.
    """
    try:
        with warnings.catch_warnings():
            # Between 1x and 2x MAX_IMAGE_PIXELS Pillow only warns: turn it into an error
            warnings.simplefilter("error", Image.DecompressionBombWarning)
            with Image.open(io.BytesIO(data), formats=ALLOWED_FORMATS) as img:
                # Cheap checks on header-declared dimensions, before decoding any pixel
                w, h = img.size
                if abs(w - h) > SQUARE_TOLERANCE:
                    raise _bad_request("Image must be square")
                if min(w, h) < MIN_SIDE:
                    raise _bad_request(f"Image too small ({MIN_SIDE}px minimum)")

                img.load()  # full decode: detects truncated files
                img = ImageOps.exif_transpose(img)  # normalize orientation (no-op for browser exports)
                has_alpha = img.mode in ("RGBA", "LA", "PA") or "transparency" in img.info
                img = img.convert("RGBA" if has_alpha else "RGB")
                img = img.resize(AVATAR_SIZE, Image.Resampling.LANCZOS)

                out = io.BytesIO()
                img.save(out, "WEBP", quality=85, method=4)  # metadata is not carried over
                return out.getvalue()
    except (Image.DecompressionBombError, Image.DecompressionBombWarning):
        raise _bad_request(f"Image too large ({MAX_SIDE}px maximum)")
    except (UnidentifiedImageError, OSError, ValueError, SyntaxError):
        raise _bad_request("Invalid or unsupported image format")


def store_avatar(webp: bytes) -> str:
    """Atomic write; returns the filename."""
    AVATAR_DIR.mkdir(parents=True, exist_ok=True)
    name = f"{uuid.uuid4()}.webp"
    tmp = AVATAR_DIR / f".{name}.tmp"
    tmp.write_bytes(webp)
    os.replace(tmp, AVATAR_DIR / name)
    return name


def url_for(filename: str) -> str:
    return f"{AVATAR_URL_PREFIX}/{filename}"


def delete_avatar_file(url_or_name: str | None) -> None:
    """Delete a file from its URL. The regex prevents path traversal."""
    if not url_or_name:
        return
    name = Path(url_or_name).name
    if _FILENAME_RE.match(name):
        (AVATAR_DIR / name).unlink(missing_ok=True)