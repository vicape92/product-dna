"""Genera ocho PNG monocromos sin red ni bibliotecas de imagen."""

import json
from pathlib import Path
from random import Random
from struct import pack
from zlib import compress, crc32


def _chunk(tag: bytes, data: bytes) -> bytes:
    return pack(">I", len(data)) + tag + data + pack(">I", crc32(tag + data))


def generate(directory: Path) -> None:
    manifest = json.loads(Path(__file__).with_name("manifest.json").read_text())
    width, height = manifest["width_px"], manifest["height_px"]
    x0, y0, x1, y1 = manifest["expected_box_px"]
    products = manifest["products"]
    shades = Random(manifest["seed"]).sample(range(20, 120), len(products))
    header = pack(">IIBBBBB", width, height, 8, 0, 0, 0, 0)
    white = b"\xff" * width
    blank = b"\x00" + white
    for product, shade in zip(products, shades, strict=True):
        body = b"\x00" + white[:x0] + bytes([shade]) * (x1 - x0) + white[x1:]
        neck_height = 200 if product["shape"] == "bottle" else 0
        neck = b"\x00" + white[:400] + bytes([shade]) * 200 + white[600:]
        pixels = (
            blank * y0
            + neck * neck_height
            + body * (y1 - y0 - neck_height)
            + blank * (height - y1)
        )
        png = (
            b"\x89PNG\r\n\x1a\n"
            + _chunk(b"IHDR", header)
            + _chunk(b"IDAT", compress(pixels))
            + _chunk(b"IEND", b"")
        )
        (directory / product["filename"]).write_bytes(png)
