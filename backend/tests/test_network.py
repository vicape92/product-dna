"""Respuestas HTTP sintéticas. Ninguna consulta DNS ni conexión real."""

import io
from unittest.mock import MagicMock

import pytest

from productdna.infrastructure import network
from productdna.infrastructure.network import Network, NetworkError

SHOP = "https://shop.example"
CDN = "https://cdn.example"
PUBLIC = "93.184.216.34"
ROBOTS = b"HTTP/1.1 404 Not Found\r\n\r\n"
OK = b"HTTP/1.1 200 OK\r\n\r\n"


@pytest.fixture
def client() -> Network:
    return Network({"shop.example", "other.example"}, {"cdn.example"}, SHOP)


class Transport:
    def __init__(self) -> None:
        self.now = 0.0
        self.answers = [PUBLIC]
        self.replies: list[bytes] = []
        self.socket = MagicMock()
        self.socket.__enter__.return_value = self.socket
        self.socket.getpeername.return_value = (PUBLIC, 443)
        self.socket.makefile.side_effect = lambda *a, **k: io.BytesIO(
            self.replies.pop(0)
        )
        self.context = MagicMock()
        self.context.wrap_socket.return_value = self.socket
        self.resolve = MagicMock(
            side_effect=lambda *a, **k: [
                (2, 1, 6, "", (addr, 443)) for addr in self.answers
            ]
        )

    def sleep(self, seconds: float) -> None:
        self.now += seconds


@pytest.fixture(autouse=True)
def wire(monkeypatch: pytest.MonkeyPatch) -> Transport:
    fake = Transport()
    monkeypatch.setattr(network, "monotonic", lambda: fake.now)
    monkeypatch.setattr(network, "sleep", fake.sleep)
    monkeypatch.setattr(network, "getaddrinfo", fake.resolve)
    monkeypatch.setattr(network, "socket", MagicMock(return_value=fake.socket))
    monkeypatch.setattr(network, "create_default_context", lambda: fake.context)
    return fake


@pytest.mark.parametrize(
    "url",
    [
        "http://shop.example/",
        "https://shop.example:444/",
        "https://shop.example:/",
        "https://@shop.example/",
        "https://u:pass@shop.example/",
        "https://shop.example.evil/",
        "https://other.example/",
        CDN + "/image",
        SHOP + "/p?%73ignature=secret",
        SHOP + "/?X-Amz-Credential=foo",
        SHOP + "/?access_token=hidden",
        SHOP + "/x\\evil",
        SHOP + "/%0dheader",
        SHOP + "/../admin",
        SHOP + "//other.example",
        " " + SHOP,
    ],
)
def test_url_policy(client: Network, wire: Transport, url: str) -> None:
    with pytest.raises(NetworkError):
        client.fetch(url)
    wire.resolve.assert_not_called()


@pytest.mark.parametrize(
    "host", ["127.0.0.1", "127.1", "2130706433", "[::1]", "0x7f.0.0.1"]
)
def test_address_even_if_configured(host: str) -> None:
    with pytest.raises(NetworkError):
        Network({host}, set(), "https://" + host)


def test_normalization_and_pinning(client: Network, wire: Transport) -> None:
    assert (
        client.validate("HTTPS://SHOP.example:443/a?variant=1#h")
        == SHOP + "/a?variant=1"
    )
    assert client.validate(CDN + "/a?v=1", image=True) == CDN + "/a?v=1"
    wire.replies = [ROBOTS, OK + b"result"]
    assert client.fetch(SHOP + "/a?variant=1") == b"result"
    assert wire.now == 1
    assert wire.resolve.call_count == 2
    assert wire.socket.connect.call_count == 2
    wire.socket.connect.assert_called_with((PUBLIC, 443))
    wire.context.wrap_socket.assert_called_with(
        wire.socket, server_hostname="shop.example"
    )
    sent = wire.socket.sendall.call_args.args[0]
    assert b"GET /a?variant=1 HTTP/1.1" in sent
    assert b"Host: shop.example" in sent and b"ProductDNA" in sent
    assert b"Cookie" not in sent and b"Authorization" not in sent


@pytest.mark.parametrize(
    "ip",
    [
        "::ffff:127.0.0.1",
        "::1",
        "10.0.0.1",
        "169.254.169.254",
        "100.64.0.1",
        "224.0.0.1",
        "64:ff9b::a00:1",
        "2002:7f00:1::",
        "fec0::1",
    ],
)
def test_mixed_dns(client: Network, wire: Transport, ip: str) -> None:
    wire.answers.append(ip)
    with pytest.raises(NetworkError, match="unsafe_address"):
        client.fetch(SHOP)
    wire.socket.connect.assert_not_called()


def test_peer_mismatch(client: Network, wire: Transport) -> None:
    wire.socket.getpeername.return_value = ("127.0.0.1", 443)
    with pytest.raises(NetworkError, match="unsafe_address"):
        client.fetch(SHOP)
    wire.socket.sendall.assert_not_called()


def test_denied_redirect(client: Network, wire: Transport) -> None:
    wire.replies = [
        ROBOTS,
        b"HTTP/1.1 302 Found\r\nLocation: https://other.example/\r\n\r\n",
    ]
    with pytest.raises(NetworkError):
        client.fetch(SHOP)
    assert wire.resolve.call_count == 2


def test_redirect_bounds(client: Network, wire: Transport) -> None:
    wire.replies = [ROBOTS] + [b"HTTP/1.1 301 Moved\r\nLocation: /p\r\n\r\n"] * 4
    with pytest.raises(NetworkError, match="redirect_limit"):
        client.fetch(SHOP)
    assert wire.resolve.call_count == 5


def test_robots_and_cdn(client: Network, wire: Transport) -> None:
    wire.replies = [
        ROBOTS,
        b"HTTP/1.1 302 Found\r\nLocation: https://cdn.example/x.png\r\n\r\n",
        OK + b"User-agent: *\nDisallow: /*.png$\n",
    ]
    with pytest.raises(NetworkError, match="robots_denied"):
        client.fetch(SHOP + "/image", image=True)
    assert wire.resolve.call_count == 3


@pytest.mark.parametrize("status", [401, 403, 429])
def test_stop_after_denial(client: Network, wire: Transport, status: int) -> None:
    wire.replies = [ROBOTS, f"HTTP/1.1 {status} denied\r\n\r\n".encode()]
    for path in ("/a", "/b"):
        with pytest.raises(NetworkError, match="access_denied"):
            client.fetch(SHOP + path)
    assert wire.resolve.call_count == 2


def test_oversized_stream(client: Network, wire: Transport) -> None:
    wire.replies = [ROBOTS, OK + b"x" * (8 * 1024 * 1024 + 1)]
    with pytest.raises(NetworkError, match="resource_too_large"):
        client.fetch(SHOP, image=True)


def test_compression_rejected(client: Network, wire: Transport) -> None:
    wire.replies = [ROBOTS, b"HTTP/1.1 200 OK\r\nContent-Encoding: gzip\r\n\r\n"]
    with pytest.raises(NetworkError, match="unsupported_encoding"):
        client.fetch(SHOP)


def test_budget(client: Network, wire: Transport) -> None:
    wire.replies = [ROBOTS] + [OK] * 79
    for _ in range(79):
        client.fetch(SHOP)
    with pytest.raises(NetworkError, match="budget_exhausted"):
        client.fetch(SHOP)
    assert wire.resolve.call_count == 80


def test_denial_with_encoded_body(client: Network, wire: Transport) -> None:
    wire.replies = [
        ROBOTS,
        b"HTTP/1.1 429 Rate limit\r\nContent-Encoding: gzip\r\n\r\n",
    ]
    for _ in range(2):
        with pytest.raises(NetworkError, match="access_denied"):
            client.fetch(SHOP)
    assert wire.resolve.call_count == 2


def test_crawl_delay_and_wildcards(client: Network, wire: Transport) -> None:
    wire.replies = [
        OK + b"User-agent: *\nDisallow: /*.png$\nCrawl-delay: 2\n",
        OK + b"allowed",
    ]
    assert client.fetch(SHOP + "/x.jpg", image=True) == b"allowed"
    assert wire.now == 2
    with pytest.raises(NetworkError, match="robots_denied"):
        client.fetch(SHOP + "/x.png", image=True)


def test_combined_budget(client: Network, wire: Transport) -> None:
    wire.replies = [ROBOTS, OK + b"123", OK + b"456"]
    client._bytes = 5
    assert client.fetch(SHOP) == b"123"
    with pytest.raises(NetworkError, match="budget_exhausted"):
        client.fetch(SHOP)


def test_dns_changes_between_requests(client: Network, wire: Transport) -> None:
    wire.replies = [ROBOTS, OK]
    client.fetch(SHOP)
    wire.answers = ["192.168.1.1"]
    with pytest.raises(NetworkError, match="unsafe_address"):
        client.fetch(SHOP)
    assert wire.socket.connect.call_count == 2


def test_slow_dns(client: Network, wire: Transport) -> None:
    def slow(
        *args: object, **kwargs: object
    ) -> list[tuple[int, int, int, str, tuple[str, int]]]:
        wire.sleep(11)
        return [(2, 1, 6, "", (PUBLIC, 443))]

    wire.resolve.side_effect = slow
    with pytest.raises(NetworkError, match="resource_timeout"):
        client.fetch(SHOP)
    wire.socket.connect.assert_not_called()


def test_image_dimensions_are_scoped_to_images(client: Network) -> None:
    url = CDN + "/a?wid=2048&hei=2867&fit=crop"
    assert client.validate(url, image=True) == url
    with pytest.raises(NetworkError):
        client.validate(SHOP + "/p?wid=2048")
    for value in ("0", "99999999", "secret", "-5", "2.5"):
        with pytest.raises(NetworkError):
            client.validate(CDN + "/a?hei=" + value, image=True)
