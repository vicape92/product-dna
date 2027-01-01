"""Simulación del intercambio con el contenedor. Sin procesos ni red."""

from unittest.mock import Mock

import pytest

from productdna.infrastructure import render as module

URL = "https://shop.example/collection"
IMAGE = "sha256:" + "a" * 64


class Reader:
    def __init__(self) -> None:
        self.calls: list[str] = []

    def validate(self, url: str, *, image: bool = False) -> str:
        if not url.startswith("https://shop.example/"):
            raise ValueError("unsupported_store")
        return url

    def fetch(self, url: str, *, image: bool = False) -> bytes:
        self.calls.append(url)
        return b"{}"


@pytest.fixture(autouse=True)
def process(monkeypatch: pytest.MonkeyPatch) -> Mock:
    monkeypatch.setenv("RENDER_HOSTS", "shop.example")
    monkeypatch.setenv("RENDER_IMAGE", IMAGE)
    command = Mock()
    monkeypatch.setattr(module, "_launch", command)
    return command


@pytest.mark.parametrize(
    ("name", "value"),
    [
        ("RENDER_HOSTS", ""),
        ("RENDER_HOSTS", "*"),
        ("RENDER_HOSTS", "other.example"),
        ("RENDER_IMAGE", ""),
        ("RENDER_IMAGE", "browser:latest"),
    ],
)
def test_closed_by_default(
    name: str, value: str, monkeypatch: pytest.MonkeyPatch, process: Mock
) -> None:
    monkeypatch.setenv(name, value)
    with pytest.raises(ValueError, match="render_unavailable"):
        module.render(Reader(), URL, b"document")
    process.assert_not_called()


def test_only_reader_fetches_script_and_json(process: Mock) -> None:
    reader = Reader()

    def worker(
        command: list[str], url: str, html: bytes, broker: module.Broker
    ) -> bytes:
        assert command[command.index("--network") + 1] == "none"
        assert "--read-only" in command
        assert "--privileged" not in command and "--volume" not in command
        assert IMAGE in command
        assert URL not in command
        assert url == URL and html == b"document"
        assert broker("script", URL + ".js") == b"{}"
        assert broker("fetch", URL + ".json") == b"{}"
        return b"<a href='/products/1'><img src='/a.jpg'></a>"

    process.side_effect = worker
    assert b"/products/1" in module.render(reader, URL, b"document")
    assert reader.calls == [URL + ".js", URL + ".json"]


@pytest.mark.parametrize(
    ("kind", "target"),
    [
        ("script", "https://other.example/x.js"),
        ("post", URL),
        ("image", URL),
        ("document", URL),
        ("xhr", "file:///tmp/x"),
    ],
)
def test_untrusted_renderer_requests(kind: str, target: str, process: Mock) -> None:
    reader = Reader()
    process.side_effect = lambda cmd, url, html, broker: broker(kind, target)
    with pytest.raises(ValueError):
        module.render(reader, URL, b"document")
    assert reader.calls == []


def test_budget(process: Mock) -> None:
    reader = Reader()

    def worker(
        command: list[str], url: str, html: bytes, broker: module.Broker
    ) -> bytes:
        for i in range(10):
            broker("script", URL + str(i) + ".js")
        return b"invalid"

    process.side_effect = worker
    with pytest.raises(ValueError):
        module.render(reader, URL, b"document")
    assert len(reader.calls) == 8


def test_protocol_over_pipes(monkeypatch: pytest.MonkeyPatch) -> None:
    import sys

    monkeypatch.undo()
    compile(module._WORKER, "render_worker", "exec")
    # Proceso de prueba con protocolo idéntico. No ejecuta HTML ni abre un navegador.
    worker = """
import base64
assert input()=="https://shop.example/collection"
assert base64.b64decode(input())==b"document"
print("script https://shop.example/listing.js",flush=True)
assert base64.b64decode(input())==b"response"
print("done",base64.b64encode(b"output").decode(),flush=True)
"""
    broker = Mock(return_value=b"response")
    assert (
        module._launch([sys.executable, "-I", "-c", worker], URL, b"document", broker)
        == b"output"
    )
    broker.assert_called_once_with("script", "https://shop.example/listing.js")


def test_synthetic_browser_opt_in(monkeypatch: pytest.MonkeyPatch) -> None:
    import os

    monkeypatch.undo()
    image = os.getenv("TEST_RENDER_IMAGE")
    if not image:
        pytest.skip("Indica TEST_RENDER_IMAGE para probar un Chromium aislado")
    monkeypatch.setenv("RENDER_IMAGE", image)
    monkeypatch.setenv("RENDER_HOSTS", "shop.example")

    class Fixture(Reader):
        def fetch(self, url: str, *, image: bool = False) -> bytes:
            self.calls.append(url)
            assert url == URL + ".js"
            return b"""document.body.innerHTML='<a href="/products/test">'
                + '<img src="/gallery-1.png"><img src="/gallery-2.png"></a>';"""

    reader = Fixture()
    document = b'<body><script src="/collection.js"></script></body>'
    output = module.render(reader, URL, document)
    assert b"/products/test" in output and b"gallery-2.png" in output
    assert reader.calls == [URL + ".js"]
