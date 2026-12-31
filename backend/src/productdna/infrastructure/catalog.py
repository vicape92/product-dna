"""Lectura estática. Un mapa de sitio nunca acredita pertenencia a una categoría."""

import json
import re
from collections.abc import Iterator
from dataclasses import dataclass, replace
from hashlib import sha256
from html.parser import HTMLParser
from typing import Any
from urllib.parse import parse_qsl, urlencode, urljoin, urlsplit

from defusedxml.ElementTree import fromstring

from productdna.application.catalog import Group, Product, Reader, Role, View


def identifier(value: str) -> str:
    return sha256(value.encode()).hexdigest()[:20]


def _allowed(
    reader: Reader, base: str, value: str, *, image: bool = False
) -> str | None:
    try:
        if not value.strip():
            return None
        return reader.validate(urljoin(base, value), image=image)
    except ValueError:
        return None


def sitemap_links(reader: Reader, url: str) -> list[str]:
    queue = [url]
    seen: set[str] = set()
    links: dict[str, None] = {}
    while queue and len(seen) < 5:
        current = queue.pop(0)
        if current in seen:
            continue
        seen.add(current)
        root = fromstring(reader.fetch(current), forbid_dtd=True)
        for loc in root.findall("./*/{*}loc"):
            target = _allowed(reader, current, loc.text or "")
            if target:
                if root.tag.split("}")[-1] == "sitemapindex":
                    if len(queue) < 5:
                        queue.append(target)
                else:
                    links[target] = None
    return list(links)


def _image(attrs: dict[str, str]) -> str:
    candidates = []
    for part in attrs.get("srcset", "").split(","):
        fields = part.split()
        if len(fields) == 2 and re.fullmatch(r"[0-9]{1,6}w", fields[1]):
            candidates.append((int(fields[1][:-1]), fields[0]))
    return max(candidates, default=(0, attrs.get("data-src") or attrs.get("src", "")))[
        1
    ]


@dataclass(frozen=True)
class _Card:
    href: str
    images: tuple[View, ...]
    variant: object


def _role(*labels: str) -> Role:
    """Sólo etiquetas explícitas. Ante señales contradictorias se conserva la duda."""
    matches: set[Role] = set()
    for label in labels:
        text = re.sub(r"[\s_-]+", " ", label.casefold()).strip()
        if text in ("full", "completa", "completo") or re.search(
            r"\b(full (view|product|shot)|vista completa|producto (completo|entero))\b",
            text,
        ):
            matches.add("full")
        if re.search(
            r"\b(close ?up|primer plano)\b|^(?:foto de |vista de )?(detalle|detail)\b",
            text,
        ):
            matches.add("detail")
        if text in ("model", "modelo") or re.search(
            r"\b(on model|model (wearing|holding)|"
            r"(?:con|en) modelo|modelo (con|llevando))\b",
            text,
        ):
            matches.add("model")
    return matches.pop() if len(matches) == 1 else "unknown"


class Listing(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.shopify = False
        self.cards: list[_Card] = []
        self.link: dict[str, str] = {}
        self.collections: dict[str, str] = {}
        self.scripts: list[str] = []
        self.href = ""
        self.label = ""
        self.ld = False

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        a = {k: v or "" for k, v in attrs}
        if tag == "meta" and a.get("name") == "generator":
            self.shopify |= a.get("content", "").lower() == "shopify"
        if tag == "script" and a.get("src", "").startswith(
            ("https://cdn.shopify.com/", "//cdn.shopify.com/")
        ):
            self.shopify = True
        if tag == "a":
            self.href = a.get("href", "")
            self.link = a
            self.label = ""
        if tag == "img" and self.href:
            src = _image(a)
            if re.search(
                r"(?:^|/)(products?|p|producto)/", self.href
            ) and not re.search(
                "logo|banner|placeholder|sprite|hover",
                src + " " + a.get("class", ""),
                re.I,
            ):
                role = _role(
                    a.get("alt", ""),
                    a.get("aria-label", ""),
                    a.get("title", ""),
                    a.get("data-view", ""),
                    self.link.get("data-view", ""),
                )
                variant = tuple(
                    a.get(k) or self.link.get(k, "")
                    for k in (
                        "data-variant-id",
                        "data-variant",
                        "data-sku",
                        "data-color",
                    )
                )
                self.cards.append(_Card(self.href, (View(src, role),), variant))
        if tag == "script":
            self.ld = a.get("type") == "application/ld+json"

    def handle_data(self, data: str) -> None:
        if self.ld:
            self.scripts.append(data)
        elif self.href:
            self.label = (self.label + data)[:100]

    def handle_endtag(self, tag: str) -> None:
        if tag == "script":
            self.ld = False
        if tag == "a":
            if re.search(
                r"(?:^|/)(collections|category|categoria)/[^/?#]+/?($|[?#])", self.href
            ):
                self.collections.setdefault(self.href, self.label.strip())
            self.href = ""


def _json_image(value: Any) -> View:
    if isinstance(value, str):
        return View(value)
    if isinstance(value, dict) and isinstance(value.get("url"), str):
        labels = (value.get(k) for k in ("caption", "description", "name"))
        return View(value["url"], _role(*(v for v in labels if isinstance(v, str))))
    return View("")


def _products(node: Any, in_list: bool = False) -> Iterator[_Card]:
    if isinstance(node, list):
        for entry in node:
            yield from _products(entry, in_list)
    elif isinstance(node, dict):
        if in_list and node.get("@type") in ("Product", "ProductGroup"):
            raw = node.get("image")
            images = (
                tuple(_json_image(v) for v in raw)
                if isinstance(raw, list)
                else (_json_image(raw),)
            )
            if images and isinstance(node.get("url"), str):
                # Cada objeto JSON-LD delimita su galería, incluso con URL compartida.
                yield _Card(node["url"], images, object())
        for key in ("@graph", "itemListElement", "item", "hasVariant"):
            if key in node:
                yield from _products(node[key], in_list or key == "itemListElement")


def _listing(reader: Reader, url: str) -> Listing:
    page = Listing()
    page.feed(reader.fetch(url).decode("utf-8", "replace"))
    page.close()
    return page


def _group(reader: Reader, url: str, title: str, page: Listing) -> Group | None:
    structured: list[_Card] = []
    for script in page.scripts:
        try:
            structured.extend(_products(json.loads(script)))
        except (ValueError, RecursionError):
            continue
    for source, cards in (("collection_html", page.cards), ("item_list", structured)):
        items: dict[str, Product] = {}
        variants: dict[str, object] = {}
        for card in cards:
            product = _allowed(reader, url, card.href)
            first = card.images[0]
            image = _allowed(reader, url, first.image_url, image=True)
            if product and image:
                parts = urlsplit(product)
                query = urlencode(
                    [
                        (k, v)
                        for k, v in parse_qsl(parts.query, keep_blank_values=True)
                        if not k.lower().startswith("utm_")
                        and k.lower() not in ("gclid", "fbclid")
                    ]
                )
                canonical = reader.validate(
                    parts._replace(query=query, fragment="").geturl()
                )
                if canonical not in items:
                    items[canonical] = Product(
                        identifier(canonical), canonical, image, first.role
                    )
                    variants[canonical] = card.variant
                if variants[canonical] != card.variant:
                    continue
                item = items[canonical]
                seen = {item.image_url, *(v.image_url for v in item.views)}
                views = list(item.views)
                for view in card.images:
                    if len(views) == 5:
                        break
                    src = (
                        image
                        if view is first
                        else _allowed(reader, url, view.image_url, image=True)
                    )
                    if src and src not in seen:
                        seen.add(src)
                        views.append(View(src, view.role))
                if len(views) > len(item.views):
                    items[canonical] = replace(item, views=tuple(views))
        if items:
            return Group(identifier(url), title, source, tuple(items.values()))
    return None


def discover(reader: Reader, url: str) -> tuple[Group, ...]:
    url = reader.validate(url)
    page = _listing(reader, url)
    path = urlsplit(url).path.strip("/")
    if not path or re.search(r"(^|/)products?/", path):
        groups: dict[str, Group] = {}
        attempted: set[str] = set()
        if not path and not page.collections and page.shopify:
            for link in sitemap_links(reader, urljoin(url, "/sitemap.xml")):
                if re.fullmatch(r"/collections/[^/]+/?", urlsplit(link).path):
                    page.collections[link] = (
                        urlsplit(link).path.strip("/").split("/")[-1][:100]
                    )
                    if len(page.collections) == 5:
                        break
        for href, title in page.collections.items():
            target = _allowed(reader, url, href)
            if not target or target in attempted:
                continue
            attempted.add(target)
            group = _group(
                reader, target, title or "Colección", _listing(reader, target)
            )
            if group:
                groups[target] = group
            if len(attempted) >= 5:
                break
        if groups:
            return tuple(groups.values())
    else:
        group = _group(reader, url, path.split("/")[-1][:100], page)
        if group:
            return (group,)
    raise ValueError("unsupported_store")
