import subprocess
from io import BytesIO
from pathlib import Path
from unittest.mock import patch

import pytest
from fixtures.generate import generate
from PIL import Image, ImageCms, ImageDraw

from productdna.domain.scoring import Exclusion, Measurement, score
from productdna.infrastructure.vision import segment, segment_isolated


def test_synthetic_collection_preserves_original_coordinates(tmp_path: Path) -> None:
    generate(tmp_path)
    measurements = []
    for path in sorted(tmp_path.glob("*.png")):
        result = segment(path.stem, path.read_bytes())
        assert isinstance(result, Measurement)
        assert (result.width_px, result.height_px) == (1000, 1500)
        assert result.box_px == pytest.approx((200, 150, 800, 1350), abs=1)
        assert result.background == pytest.approx((100, 0, 0), abs=0.1)
        assert result.uniformity == 0
        measurements.append(result)
    assert score(measurements).score == 100


def _encode(image: Image.Image, fmt: str = "PNG") -> bytes:
    stream = BytesIO()
    image.save(stream, format=fmt)
    return stream.getvalue()


def _object(color: str = "black") -> Image.Image:
    image = Image.new("RGB", (200, 150), "white")
    ImageDraw.Draw(image).rectangle((50, 30, 149, 119), fill=color)
    return image


@pytest.mark.parametrize("fmt", ["JPEG", "PNG", "WEBP"])
def test_profile_orientation_and_color(fmt: str) -> None:
    image = Image.new("RGB", (200, 150), "red")
    ImageDraw.Draw(image).rectangle((50, 10, 149, 119), fill="black")
    exif = Image.Exif()
    exif[274] = 6
    profile = ImageCms.ImageCmsProfile(ImageCms.createProfile("sRGB"))
    stream = BytesIO()
    image.save(stream, fmt, exif=exif, icc_profile=profile.tobytes())
    result = segment("bag", stream.getvalue())
    assert isinstance(result, Measurement)
    assert (result.width_px, result.height_px) == (150, 200)
    assert result.box_px == pytest.approx((30, 50, 140, 150), abs=1)
    assert result.background == pytest.approx((53.24, 80.09, 67.20), abs=1)


def test_handle_and_soft_shadow() -> None:
    image = _object()
    draw = ImageDraw.Draw(image)
    draw.ellipse((75, 12, 125, 45), outline="black", width=5)
    draw.rectangle((50, 120, 166, 130), fill="#eeeeee")
    result = segment("bag", _encode(image))
    assert isinstance(result, Measurement)
    assert result.box_px == (50, 12, 150, 120)


@pytest.mark.parametrize(
    ("image", "reason"),
    [
        (_object("#eeeeee"), "low_contrast"),
        (Image.new("RGBA", (30, 30)), "transparent"),
    ],
)
def test_unusable_images(image: Image.Image, reason: str) -> None:
    assert segment("a", _encode(image)) == Exclusion("a", reason)


def test_reject_animated_image() -> None:
    stream = BytesIO()
    _object().save(stream, "PNG", save_all=True, append_images=[_object("blue")])
    assert segment("a", stream.getvalue()) == Exclusion("a", "animated")


def test_reject_multiple_components_or_clipping() -> None:
    image = _object()
    draw = ImageDraw.Draw(image)
    draw.rectangle((5, 15, 30, 100), fill="blue")
    assert segment("a", _encode(image)) == Exclusion("a", "multiple_components")
    draw.rectangle((0, 15, 60, 100), fill="blue")
    assert segment("a", _encode(image)) == Exclusion("a", "edge_contact")


def test_reject_small_object() -> None:
    image = Image.new("RGB", (200, 150), "white")
    ImageDraw.Draw(image).rectangle((5, 5, 10, 10), fill="black")
    assert segment("a", _encode(image)) == Exclusion("a", "mask_area")


@pytest.mark.parametrize("data", [b"<svg/>", b"\x89PNG\r\n\x1a\n", b""])
def test_reject_invalid_images(data: bytes) -> None:
    assert segment("a", data) == Exclusion("a", "unreadable")


def test_isolated_worker() -> None:
    data = _encode(_object())
    assert segment_isolated("a", data) == segment("a", data)
    assert segment_isolated("a", bytes(8 * 1024**2 + 1)) == Exclusion(
        "a", "image_too_large"
    )


def test_isolated_evidence() -> None:
    from productdna.infrastructure.vision import segment_evidence

    stream = BytesIO()
    exif = Image.Exif()
    exif[270] = "private"
    _object().save(stream, "PNG", exif=exif)
    result, preview, contour = segment_evidence("p1", stream.getvalue())
    assert isinstance(result, Measurement)
    with Image.open(BytesIO(preview)) as image:
        assert image.format == "JPEG" and not image.getexif()
        assert max(image.size) <= 320
    assert len(contour) == 4
    assert min(x for x, _ in contour) == pytest.approx(0.25, abs=0.01)
    assert max(y for _, y in contour) == pytest.approx(0.8, abs=0.01)


def test_pixel_limit() -> None:
    data = _encode(Image.new("1", (4801, 5000)))
    assert segment("a", data) == Exclusion("a", "image_too_large")


def test_complex_background() -> None:
    image = _object()
    ImageDraw.Draw(image).rectangle((0, 0, 199, 9), fill="#cccccc")
    assert segment("a", _encode(image)) == Exclusion("a", "complex_background")


@pytest.mark.parametrize(
    ("error", "reason"),
    [
        (subprocess.TimeoutExpired("worker", 10), "decoder_timeout"),
        (subprocess.CalledProcessError(-9, "worker"), "decoder_failed"),
    ],
)
def test_worker_failure(error: Exception, reason: str) -> None:
    with patch("subprocess.run", side_effect=error):
        assert segment_isolated("a", b"data") == Exclusion("a", reason)


def test_ambiguous_line_has_no_polygon() -> None:
    image = Image.new("RGB", (40, 40), "white")
    ImageDraw.Draw(image).line((20, 5, 20, 34), fill="black")
    assert segment("a", _encode(image)) == Exclusion("a", "ambiguous_mask")


def test_isolated_edge_preserves_frame_without_thumbnail() -> None:
    from productdna.domain.profiles import FrameExclusion
    from productdna.infrastructure.vision import segment_evidence

    image = _object()
    ImageDraw.Draw(image).rectangle((0, 35, 60, 100), fill="black")
    assert segment_evidence("p", _encode(image)) == (
        FrameExclusion("p", "edge_contact", 200, 150),
        b"",
        [],
    )
