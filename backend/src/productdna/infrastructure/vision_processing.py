"""Máscara para objetos aislados y contrastados sobre fondos uniformes."""

from io import BytesIO

import cv2
import numpy as np
from PIL import Image, ImageCms, ImageOps

from productdna.domain.scoring import Exclusion, Measurement

from .vision import MAX_BYTES, WorkerOutput


class _Reject(Exception):
    pass


def _prepare(data: bytes) -> tuple[Image.Image, int, int]:
    if len(data) > MAX_BYTES:
        raise _Reject("image_too_large")
    with Image.open(BytesIO(data), formats=("PNG", "JPEG", "WEBP")) as source:
        if source.width * source.height > 24_000_000:
            raise _Reject("image_too_large")
        if getattr(source, "is_animated", False):
            raise _Reject("animated")
        source.load()
        if source.has_transparency_data:
            if source.convert("RGBA").getchannel("A").getextrema() != (255, 255):
                raise _Reject("transparent")
        ImageOps.exif_transpose(source, in_place=True)
        width, height = source.size
        # Vecino más cercano para no crear un halo en el borde de la máscara.
        source.thumbnail((1024, 1024), Image.Resampling.NEAREST, reducing_gap=None)
        profile = source.info.get("icc_profile")
        if profile:
            original = ImageCms.ImageCmsProfile(BytesIO(profile))
            image = ImageCms.profileToProfile(
                source.convert("RGB") if source.mode in ("P", "RGBA") else source,
                original,
                ImageCms.createProfile("sRGB"),
                outputMode="RGB",
            )
            if image is None:
                raise _Reject("invalid_profile")
        elif source.mode == "CMYK":
            raise _Reject("invalid_profile")
        else:
            image = source.convert("RGB")
        image.info.clear()
        return image, width, height


def _measure(
    product_id: str, image: Image.Image, width: int, height: int
) -> WorkerOutput:
    w, h = image.size
    lab = cv2.cvtColor(np.asarray(image, dtype=np.float32) / 255, cv2.COLOR_RGB2LAB)
    band = np.ones((h, w), dtype=bool)
    dx, dy = max(1, round(w / 10)), max(1, round(h / 10))
    band[dy:-dy, dx:-dx] = False
    seed = np.median(lab[band], axis=0)
    # La separación conservadora evita incluir sombras suaves en la caja.
    mask = (np.linalg.norm(lab - seed, axis=2) > 22).astype(np.uint8)
    count, labels, stats, _ = cv2.connectedComponentsWithStats(mask)
    if count <= 1:
        raise _Reject("low_contrast")
    areas = stats[1:, cv2.CC_STAT_AREA]
    index = int(np.argmax(areas)) + 1
    x, y, bw, bh, area = map(int, stats[index])
    if not 0.01 <= area / (w * h) <= 0.95:
        raise _Reject("mask_area")
    if np.count_nonzero(areas >= area * 0.05) > 1:
        raise _Reject("multiple_components")
    if x == 0 or y == 0 or x + bw == w or y + bh == h:
        raise _Reject("edge_contact")
    dilated = cv2.dilate(mask, np.ones((5, 5), np.uint8))
    samples = lab[band & (dilated == 0)]
    if len(samples) < w * h * 0.05:
        raise _Reject("insufficient_background")
    color = np.median(samples, axis=0)
    variation = float(np.percentile(np.linalg.norm(samples - color, axis=1), 90))
    box = (
        round(x * width / w),
        round(y * height / h),
        round((x + bw) * width / w),
        round((y + bh) * height / h),
    )
    result = Measurement(
        product_id,
        width,
        height,
        box,
        (float(color[0]), float(color[1]), float(color[2])),
        variation,
    )
    if reason := result.rejection():
        raise _Reject(reason)
    contours, _ = cv2.findContours(
        (labels == index).astype(np.uint8), cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE
    )
    polygon = cv2.approxPolyDP(contours[0], max(w, h) * 0.002, True)
    if len(polygon) < 3 or cv2.contourArea(polygon) == 0:
        raise _Reject("ambiguous_mask")
    points = [((int(a) + 0.5) / w, (int(b) + 0.5) / h) for a, b in polygon[:, 0]]
    return WorkerOutput(result=result, thumbnail=_thumbnail(image), contour=points)


def _thumbnail(image: Image.Image) -> bytes:
    image.thumbnail((320, 320))
    thumbnail = BytesIO()
    image.save(thumbnail, "JPEG", quality=85)
    return thumbnail.getvalue()


def analyze(product_id: str, data: bytes) -> WorkerOutput:
    try:
        image, width, height = _prepare(data)
        try:
            return _measure(product_id, image, width, height)
        except _Reject as error:
            return WorkerOutput(
                result=Exclusion(product_id, str(error)),
                frame=(width, height),
                thumbnail=_thumbnail(image)
                if str(error)
                in ("edge_contact", "multiple_components", "ambiguous_mask")
                else b"",
            )
    except _Reject as error:
        reason = str(error)
    except Image.DecompressionBombError:
        reason = "image_too_large"
    except (OSError, ValueError, SyntaxError, ImageCms.PyCMSError, cv2.error):
        reason = "unreadable"
    return WorkerOutput(result=Exclusion(product_id, reason))
