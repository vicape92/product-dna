import json
from pathlib import Path
from zlib import decompress

from fixtures.generate import generate


def test_synthetic_collection(tmp_path: Path) -> None:
    manifest = json.loads(
        (Path(__file__).parent / "fixtures/manifest.json").read_text()
    )
    generate(tmp_path)
    images = sorted(tmp_path.glob("*.png"))
    assert len(images) == len(manifest["products"]) == 8
    shades = set()
    for product in manifest["products"]:
        png = (tmp_path / product["filename"]).read_bytes()
        assert png.startswith(b"\x89PNG\r\n\x1a\n")
        # PNG monocromo de 8 bits con un IDAT y filtro cero en cada fila.
        pixels = decompress(png.split(b"IDAT", 1)[1])
        assert len(pixels) == 1500 * 1001
        bounds = []
        for y in range(1500):
            start = y * 1001
            assert pixels[start] == 0
            row = pixels[start + 1 : start + 1001]
            if row.strip(b"\xff"):
                bounds.append(
                    (1000 - len(row.lstrip(b"\xff")), y, len(row.rstrip(b"\xff")))
                )
        box = [
            min(x for x, _, _ in bounds),
            bounds[0][1],
            max(x for _, _, x in bounds),
            bounds[-1][1] + 1,
        ]
        assert box == manifest["expected_box_px"] == [200, 150, 800, 1350]
        shades.add(pixels[750 * 1001 + 501])
    assert len(shades) == 8
