"""Servidor temporal para Playwright. Sólo usa el catálogo sintético local."""

from pathlib import Path
from tempfile import TemporaryDirectory

import uvicorn
from fastapi.staticfiles import StaticFiles
from fixtures.generate import generate
from PIL import Image, ImageDraw
from test_api import Shop

from productdna.bootstrap import create_app


def main() -> None:
    with TemporaryDirectory() as directory:
        root = Path(directory)
        generate(root)
        # Una referencia pequeña sobre blanco para comprobar la ficha desviada.
        image = Image.new("RGB", (1000, 1500), "white")
        ImageDraw.Draw(image).rectangle((300, 420, 699, 1079), fill="black")
        image.save(root / "p7.png")
        app = create_app(root, lambda url: Shop(root))
        dist = Path(__file__).resolve().parents[2] / "frontend/dist"
        app.mount("/", StaticFiles(directory=dist, html=True))
        uvicorn.run(app, host="127.0.0.1", port=4129, access_log=False)


if __name__ == "__main__":
    main()
