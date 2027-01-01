"""Renderizado optativo. Chromium no puede conectarse a la red del anfitrión."""

import base64
import os
import re
import select
import subprocess
from collections.abc import Callable
from time import monotonic
from urllib.parse import urlsplit

from productdna.application.catalog import Reader

type Broker = Callable[[str, str], bytes]
_LIMIT = 2 * 1024**2
_ERROR = "render_unavailable"

# Se ejecuta sólo en la imagen verificada. El DOM vuelve como datos no fiables.
_WORKER = r"""
import base64
import signal
import shutil
from playwright.sync_api import sync_playwright

signal.alarm(25)
url=input()
document=base64.b64decode(input(),validate=True)
csp=("default-src 'none'; script-src 'self' 'unsafe-inline'; "
     "connect-src 'self'; style-src 'unsafe-inline'; form-action 'none'; "
     "base-uri 'none'; frame-src 'none'; worker-src 'none'")
initial=True

def handle(route):
    global initial
    request=route.request
    kind=request.resource_type
    if initial and request.url==url and kind=="document":
        initial=False
        route.fulfill(body=document,content_type="text/html; charset=utf-8",
                      headers={"Content-Security-Policy":csp})
    elif (kind in ("script","xhr","fetch") and request.method=="GET"
          and len(request.url)<=4096 and request.frame==page.main_frame):
        print(kind,request.url,flush=True)
        data=base64.b64decode(input(),validate=True)
        mime="application/javascript" if kind=="script" else "application/json"
        route.fulfill(body=data,content_type=mime)
    else:
        route.abort()

with sync_playwright() as pw:
    browser=pw.chromium.launch(chromium_sandbox=True,headless=True,timeout=5000,
        executable_path=shutil.which("chromium"))
    context=browser.new_context(service_workers="block",accept_downloads=False)
    context.route("**/*",handle)
    page=context.new_page()
    page.goto(url,wait_until="domcontentloaded",timeout=15000)
    for _ in range(4):
        page.wait_for_timeout(250)
        page.evaluate('''() => {
            window.scrollBy(0, window.innerHeight);
            const galleries = document.querySelectorAll(
                '[data-gallery], .gallery, [aria-roledescription="carousel"]'
            );
            for (const gallery of [...galleries].slice(0, 30))
                gallery.scrollBy(gallery.clientWidth, 0);
        }''')
    page.wait_for_timeout(250)
    result=page.content().encode()
    browser.close()
    if len(result)<=2097152:
        print("done",base64.b64encode(result).decode(),flush=True)
"""


def _command(image: str) -> list[str]:
    return [
        "docker",
        "--host",
        "unix:///var/run/docker.sock",
        "run",
        "--rm",
        "--interactive",
        "--pull=never",
        "--network",
        "none",
        "--log-driver=none",
        "--read-only",
        "--user",
        "10001:10001",
        "--cap-drop=ALL",
        "--security-opt=no-new-privileges",
        "--memory=768m",
        "--cpus=1",
        "--pids-limit=128",
        "--tmpfs",
        "/tmp:rw,nosuid,nodev,size=128m",
        "--env",
        "HOME=/tmp",
        "--entrypoint",
        "python",
        image,
        "-I",
        "-c",
        _WORKER,
    ]


def _launch(command: list[str], url: str, html: bytes, broker: Broker) -> bytes:
    deadline = monotonic() + 25

    def remaining() -> float:
        left = deadline - monotonic()
        if left <= 0:
            raise TimeoutError
        return left

    with subprocess.Popen(
        command,
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        env={"PATH": "/usr/local/bin:/usr/bin:/bin"},
    ) as child:
        assert child.stdin and child.stdout
        writer, reader = child.stdin.fileno(), child.stdout.fileno()
        try:
            os.set_blocking(writer, False)
            outgoing = url.encode() + b"\n" + base64.b64encode(html) + b"\n"
            while True:
                block = memoryview(outgoing)
                while block:
                    if not select.select([], [writer], [], remaining())[1]:
                        raise TimeoutError
                    block = block[os.write(writer, block) :]
                line = bytearray()
                while not line.endswith(b"\n"):
                    if not select.select([reader], [], [], remaining())[0]:
                        raise TimeoutError
                    chunk = os.read(reader, 65536)
                    if not chunk or len(line) + len(chunk) > 3 * 1024**2:
                        raise ValueError(_ERROR)
                    line.extend(chunk)
                kind, _, value = line[:-1].decode("ascii").partition(" ")
                if kind == "done":
                    if child.wait(timeout=remaining()) != 0:
                        raise ValueError(_ERROR)
                    return base64.b64decode(value, validate=True)
                if len(value) > 4096:
                    raise ValueError(_ERROR)
                outgoing = base64.b64encode(broker(kind, value)) + b"\n"
        finally:
            if child.poll() is None:
                child.kill()


def render(reader: Reader, url: str, html: bytes) -> bytes:
    """RENDER_IMAGE es un ID local sha256 de una imagen sin credenciales."""
    url = reader.validate(url)
    host = urlsplit(url).netloc
    allowed = {h.strip().lower() for h in os.getenv("RENDER_HOSTS", "").split(",")}
    image = os.getenv("RENDER_IMAGE", "")
    if (
        not host
        or host not in allowed
        or not re.fullmatch(r"sha256:[0-9a-f]{64}", image)
        or not 0 < len(html) <= _LIMIT
    ):
        raise ValueError(_ERROR)
    pending = 8

    def broker(kind: str, target: str) -> bytes:
        nonlocal pending
        if kind not in {"script", "fetch", "xhr"} or not pending:
            raise ValueError(_ERROR)
        target = reader.validate(target)
        if urlsplit(target).netloc != host:
            raise ValueError(_ERROR)
        pending -= 1
        data = reader.fetch(target)
        if len(data) > _LIMIT:
            raise ValueError(_ERROR)
        return data

    try:
        result = _launch(_command(image), url, html, broker)
    except (OSError, subprocess.SubprocessError):
        raise ValueError(_ERROR) from None
    if not 0 < len(result) <= _LIMIT:
        raise ValueError(_ERROR)
    return result
