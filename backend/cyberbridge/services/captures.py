"""Local image processing and capture guidance. Source uploads are never persisted."""

import base64
from dataclasses import dataclass
from io import BytesIO
from threading import BoundedSemaphore
import warnings

from .adaptive import GOOGLE_MFA, GOOGLE_SHARING, MICROSOFT_MFA, MICROSOFT_SHARING

MAX_IMAGE = 2 * 1024 * 1024
MAX_BASE64 = 4 * ((MAX_IMAGE + 2) // 3)
MAX_CAPTURE_BODY = MAX_BASE64 + 4096
MAX_CLEAN = 512 * 1024
MAX_PIXELS = 4_194_304
RETENTION_SECONDS = 7 * 86400
_DECODERS = BoundedSemaphore(2)

CAPTURE_GUIDES = {
    "google_account": {"label": "Google Workspace account security", "guidance": "Open the approved Google Admin security settings. Capture the 2-Step Verification policy for a synthetic group. Hide member identifiers and recovery details.", "references": [{"label": "Google Workspace 2-Step Verification", "url": GOOGLE_MFA}]},
    "microsoft_account": {"label": "Microsoft 365 account security", "guidance": "Ask your administrator to show the Entra multifactor authentication or security defaults policy. Capture the setting without users, tenant identifiers or sign-in records.", "references": [{"label": "Microsoft multifactor authentication", "url": MICROSOFT_MFA}]},
    "mfa": {"label": "Multi-factor authentication", "guidance": "Capture just the on/off or enrollment policy for a test account. Hide phone numbers, setup codes, QR codes and backup codes.", "references": []},
    "cloud_sharing": {"label": "Cloud document sharing", "guidance": "Open sharing settings for a synthetic file in Google Drive or SharePoint. Capture the general-access setting and access role. Hide email addresses, links and anything in the file.", "references": [{"label": "Google Drive sharing", "url": GOOGLE_SHARING}, {"label": "SharePoint sharing", "url": MICROSOFT_SHARING}]},
    "employee_access": {"label": "Employee access settings", "guidance": "Capture the role and permission columns for a synthetic user. Hide all names, email addresses and identifiers.", "references": []},
    "website_admin": {"label": "Website administration", "guidance": "Capture the update or access policy for a demonstration website. Exclude administrator names, access keys, unusual URLs and customer information.", "references": []},
    "backups": {"label": "Backup configuration", "guidance": "Capture the scheduling or restore status for a test backup. Hide paths, file names, account IDs and backup links.", "references": []},
}


class ImageBusy(RuntimeError):
    pass


class ImageUnavailable(RuntimeError):
    pass


@dataclass(frozen=True, slots=True)
class CleanImage:
    content: bytes
    width: int
    height: int


def clean(encoded: object) -> CleanImage:
    if not isinstance(encoded, str) or not 1 <= len(encoded) <= MAX_BASE64:
        raise ValueError("Choose a PNG or JPEG of 2 MiB or less")
    if not _DECODERS.acquire(blocking=False):
        raise ImageBusy("Image processing is busy. Try again shortly.")
    try:
        return _clean(encoded)
    finally:
        _DECODERS.release()


def _clean(encoded: str) -> CleanImage:
    try:
        from PIL import Image, UnidentifiedImageError
    except ImportError:
        raise ImageUnavailable("Install the local image dependency before uploading evidence") from None
    try:
        raw = base64.b64decode(encoded, validate=True)
        if len(raw) > MAX_IMAGE:
            raise ValueError
        with warnings.catch_warnings():
            warnings.simplefilter("error", Image.DecompressionBombWarning)
            with Image.open(BytesIO(raw), formats=("PNG", "JPEG")) as source:
                if source.width * source.height > MAX_PIXELS or source.width < 1 or source.height < 1:
                    raise ValueError
                if getattr(source, "n_frames", 1) != 1:
                    raise ValueError
                source.verify()
        with Image.open(BytesIO(raw), formats=("PNG", "JPEG")) as source:
            source.thumbnail((1600, 1600))
            with source.convert("RGB") as pixels, Image.new("RGB", pixels.size) as sanitized:
                sanitized.paste(pixels)
                for maximum in (1600, 1200, 900):
                    sanitized.thumbnail((maximum, maximum))
                    with BytesIO() as output:
                        sanitized.save(output, format="PNG", optimize=True)
                        if output.tell() <= MAX_CLEAN:
                            return CleanImage(output.getvalue(), sanitized.width, sanitized.height)
    except (OSError, ValueError, SyntaxError, UnidentifiedImageError, Image.DecompressionBombError, Image.DecompressionBombWarning):
        raise ValueError("Use an intact single-frame PNG or JPEG, at most 2 MiB and 4 megapixels") from None
    raise ValueError("Crop the image to the setting you want to show and try again")
