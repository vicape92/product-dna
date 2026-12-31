"""Salida HTTPS para una auditoría, limitada a orígenes configurados."""

import re
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from http.client import HTTPConnection, HTTPException, HTTPResponse
from ipaddress import IPv4Address, IPv6Address, ip_address
from socket import AF_INET, AF_INET6, SHUT_RDWR, SOCK_STREAM, getaddrinfo, socket
from ssl import SSLError, create_default_context
from threading import Lock, Timer
from time import monotonic, sleep
from urllib.parse import parse_qsl, unquote, urljoin, urlsplit, urlunsplit

_MIB = 1024**2
_DNS = ThreadPoolExecutor(max_workers=2, thread_name_prefix="productdna-dns")
_AGENT = "ProductDNA"
_HOST = re.compile(r"(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63}")
_PARAMS = re.compile(
    r"variant|id|sku|color|size|width|height|w|h|v|format|quality|q|crop|fit|"
    r"page|sort_by|from|to|utm_[a-z]+|gclid|fbclid",
    re.I,
)


class NetworkError(ValueError):
    """El código no contiene direcciones, tokens ni fragmentos de la respuesta."""


def _allowed_param(key: str, value: str, image: bool) -> bool:
    if image and key in {"wid", "hei"}:
        return bool(re.fullmatch(r"[1-9][0-9]{0,4}", value)) and int(value) <= 8192
    return bool(_PARAMS.fullmatch(key) and re.fullmatch(r"[\w.,+ -]{0,128}", value))


def _normalize(url: str, *, image: bool = False) -> tuple[str, str]:
    if len(url) > 4096 or not url.isascii() or re.search(r"[\x00-\x20\x7f\\]", url):
        raise NetworkError("invalid_url")
    try:
        parts = urlsplit(url)
        host = parts.hostname or ""
        query = parse_qsl(
            parts.query, keep_blank_values=True, strict_parsing=True, max_num_fields=32
        )
    except ValueError:
        raise NetworkError("invalid_url") from None
    if (
        parts.scheme != "https"
        or not _HOST.fullmatch(host)
        or len(host) > 253
        or parts.netloc.lower() not in (host, host + ":443")
        or parts.path.startswith("//")
        or re.search(r"%(?![a-fA-F0-9]{2})|%2[fF]|%25", url)
        or re.search(r"[\x00-\x1f\x7f\\]", unquote(url))
        or any(seg in {".", ".."} for seg in unquote(parts.path).split("/"))
        or any(not _allowed_param(k, v, image) for k, v in query)
    ):
        raise NetworkError("invalid_url")
    return host, urlunsplit(("https", host, parts.path or "/", parts.query, ""))


def _remaining(deadline: float) -> float:
    left = deadline - monotonic()
    if left <= 0:
        raise NetworkError("resource_timeout")
    return left


def _public(addr: IPv4Address | IPv6Address) -> bool:
    if not addr.is_global or addr.is_multicast or addr.is_reserved:
        return False
    if isinstance(addr, IPv6Address):
        # Sólo unicast global nativo. Excluye mapeo, NAT64, Teredo y 6to4.
        return (
            int(addr) >> 125 == 1
            and addr.sixtofour is None
            and addr.teredo is None
            and not addr.is_site_local
        )
    return True


def _resolve(host: str, deadline: float) -> IPv4Address | IPv6Address:
    future = _DNS.submit(getaddrinfo, host, 443, type=SOCK_STREAM)
    try:
        records = future.result(timeout=_remaining(deadline))
    finally:
        future.cancel()
    addresses = [ip_address(str(row[4][0])) for row in records]
    if not addresses or not all(_public(addr) for addr in addresses):
        raise NetworkError("unsafe_address")
    return addresses[0]


def _target(url: str) -> str:
    parts = urlsplit(url)
    return parts.path + ("?" + parts.query if parts.query else "")


@dataclass(frozen=True)
class _Rules:
    forbidden: tuple[str, ...]
    delay: float

    @classmethod
    def parse(cls, body: bytes) -> "_Rules":
        # Conservador: acumular prohibiciones aplicables, sin levantar una
        # prohibición general por una excepción más específica.
        applies = False
        forbidden: list[str] = []
        delay = 1.0
        rules_started = False
        for line in body.decode("utf-8-sig").splitlines():
            field, _, value = line.split("#", 1)[0].partition(":")
            field, value = field.strip().lower(), value.strip()
            if field == "user-agent":
                if rules_started:
                    applies = False
                    rules_started = False
                applies |= value.lower() in ("*", _AGENT.lower())
            elif field in {"disallow", "allow", "crawl-delay", "request-rate"}:
                rules_started = True
                if not applies:
                    continue
                if field == "disallow" and value:
                    forbidden.append(unquote(value))
                elif field == "crawl-delay":
                    delay = max(delay, float(value))
                elif field == "request-rate":
                    count, seconds = value.split("/")
                    if int(count) <= 0:
                        raise NetworkError("robots_denied")
                    delay = max(delay, int(seconds))
        return cls(tuple(forbidden), delay)

    def check(self, url: str) -> None:
        path = unquote(_target(url))
        for pattern in self.forbidden:
            if _matches(path, pattern):
                raise NetworkError("robots_denied")


def _matches(path: str, pattern: str) -> bool:
    # Sólo * y $ tienen semántica especial. Sin regex de origen externo.
    parts = pattern.removesuffix("$").split("*")
    if len(parts) == 1:
        return path == parts[0] if pattern.endswith("$") else path.startswith(parts[0])
    if not path.startswith(parts[0]):
        return False
    start = len(parts[0])
    for part in parts[1:-1]:
        pos = path.find(part, start)
        if pos < 0:
            return False
        start = pos + len(part)
    if pattern.endswith("$"):
        return path.endswith(parts[-1], start)
    return path.find(parts[-1], start) >= 0


def _shutdown(sock: socket) -> None:
    try:
        sock.shutdown(SHUT_RDWR)
    except OSError:
        pass


class Network:
    """Una instancia por trabajo. Las lecturas se serializan, también en CDN."""

    def __init__(self, store_hosts: set[str], image_hosts: set[str], start_url: str):
        self._origin, _ = _normalize(start_url)
        if self._origin not in {h.lower() for h in store_hosts}:
            raise NetworkError("unsupported_store")
        self._images = {h.lower() for h in image_hosts}
        self._last: dict[str, float] = {}
        self._rules: dict[str, _Rules] = {}
        self._blocked: set[str] = set()
        self._requests = 80
        self._bytes = 80 * _MIB
        self._seconds = 180.0
        self._lock = Lock()

    def validate(self, url: str, *, image: bool = False) -> str:
        host, canonical = _normalize(url, image=image)
        if host != self._origin and not (image and host in self._images):
            raise NetworkError("unsupported_store")
        return canonical

    def fetch(self, url: str, *, image: bool = False) -> bytes:
        with self._lock:
            start = monotonic()
            deadline = start + min(10, self._seconds)
            try:
                for hop in range(4):
                    url = self.validate(url, image=image)
                    host = urlsplit(url).netloc
                    if host in self._blocked:
                        raise NetworkError("access_denied")
                    if host not in self._rules:
                        robots = self._request(host, "/robots.txt", deadline, 2 * _MIB)
                        if isinstance(robots, str):
                            raise NetworkError("robots_denied")
                        self._rules[host] = _Rules.parse(robots)
                    self._rules[host].check(url)
                    result = self._request(
                        host, _target(url), deadline, (8 if image else 2) * _MIB
                    )
                    if isinstance(result, bytes):
                        return result
                    if hop == 3:
                        break
                    url = urljoin(url, result)
                raise NetworkError("redirect_limit")
            except NetworkError:
                raise
            except TimeoutError:
                raise NetworkError("resource_timeout") from None
            except (HTTPException, OSError, ValueError, OverflowError):
                raise NetworkError("unavailable") from None
            finally:
                self._seconds -= monotonic() - start

    def _request(
        self, host: str, target: str, deadline: float, limit: int
    ) -> bytes | str:
        for attempt in range(2):
            if self._requests <= 0 or self._bytes <= 0 or self._seconds <= 0:
                raise NetworkError("budget_exhausted")
            if host in self._last:
                delay = self._rules.get(host, _Rules((), 1)).delay
                wait = self._last[host] + delay - monotonic()
                if wait >= _remaining(deadline):
                    raise NetworkError("resource_timeout")
                if wait > 0:
                    sleep(wait)
            self._requests -= 1
            self._last[host] = monotonic()
            try:
                return self._get(host, target, deadline, limit)
            except (TimeoutError, SSLError):
                raise
            except ConnectionError:
                if attempt:
                    raise
        raise NetworkError("unavailable")

    def _get(self, host: str, target: str, deadline: float, limit: int) -> bytes | str:
        addr = _resolve(host, deadline)
        with socket(AF_INET if addr.version == 4 else AF_INET6, SOCK_STREAM) as raw:
            raw.settimeout(_remaining(deadline))
            raw.connect((str(addr), 443))
            raw.settimeout(_remaining(deadline))
            with create_default_context().wrap_socket(raw, server_hostname=host) as tls:
                if ip_address(tls.getpeername()[0]) != addr:
                    raise NetworkError("unsafe_address")
                conn = HTTPConnection(host, 443)
                conn.auto_open = 0
                conn.sock = tls
                timer = Timer(_remaining(deadline), _shutdown, args=(tls,))
                timer.start()
                try:
                    self._last[host] = monotonic()
                    conn.request(
                        "GET",
                        target,
                        headers={
                            "User-Agent": _AGENT + "/0.1",
                            "Accept-Encoding": "identity",
                            "Connection": "close",
                        },
                    )
                    with conn.getresponse() as response:
                        if response.status in (401, 403, 429):
                            self._blocked.add(host)
                            raise NetworkError("access_denied")
                        data = self._read(response, limit, deadline)
                        if response.status == 404 and target == "/robots.txt":
                            return b""
                        if response.status in (301, 302, 303, 307, 308):
                            location = response.getheader("Location")
                            if not location or re.search(
                                r"[\x00-\x20\x7f\\]", location
                            ):
                                raise NetworkError("invalid_redirect")
                            return location
                        if response.status != 200:
                            raise NetworkError("unavailable")
                        return data
                finally:
                    timer.cancel()
                    conn.close()

    def _read(self, response: HTTPResponse, limit: int, deadline: float) -> bytes:
        if response.getheader("Content-Encoding", "identity").lower() != "identity":
            raise NetworkError("unsupported_encoding")
        data = bytearray()
        while True:
            _remaining(deadline)
            chunk = response.read1(min(65536, limit - len(data) + 1, self._bytes + 1))
            _remaining(deadline)
            if not chunk:
                if response.length:
                    raise NetworkError("unavailable")
                return bytes(data)
            self._bytes -= len(chunk)
            if self._bytes < 0:
                raise NetworkError("budget_exhausted")
            data.extend(chunk)
            if len(data) > limit:
                raise NetworkError("resource_too_large")
