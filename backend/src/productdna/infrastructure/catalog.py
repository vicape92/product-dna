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

from productdna.application.catalog import Group, Product, Reader, Role, View, sample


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


_CATEGORY = re.compile(
    r"(?:^|/)(?:collections|category|categoria)/[^/?#]+/?($|[?#])"
    r"|(?:^|/)[a-z]{2}/[a-z]{2}/c/[^?#]+"
)


class Listing(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.next_href = ""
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
        if tag in ("a", "link") and "next" in a.get("rel", "").lower().split():
            self.next_href = self.next_href or a.get("href", "")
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
            if _CATEGORY.search(self.href):
                self.collections.setdefault(self.href, self.label.strip())
            self.href = ""


def _json_image(value: Any) -> View:
    if isinstance(value, str):
        return View(value)
    if isinstance(value, dict):
        url = value.get("url") or value.get("contentUrl")
        if not isinstance(url, str):
            return View("")
        labels = (value.get(k) for k in ("caption", "description", "name"))
        return View(url, _role(*(v for v in labels if isinstance(v, str))))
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


def _pagination(url: str) -> tuple[str, str, list[tuple[str, str]], int]:
    parts = urlsplit(url)
    filters = parse_qsl(parts.query, keep_blank_values=True)
    pages = [v for k, v in filters if k == "page"]
    if len(pages) > 1 or (pages and not re.fullmatch(r"[1-9][0-9]{0,5}", pages[0])):
        return parts.netloc, parts.path, [], 0
    return (
        parts.netloc,
        parts.path,
        sorted((k, v) for k, v in filters if k != "page"),
        int(pages[0]) if pages else 1,
    )


def _collection(
    reader: Reader, url: str, title: str, page: Listing, extended: bool
) -> Group | None:
    group = _group(reader, url, title, page)
    if not extended or not group:
        return group
    items = {p.product_id: p for p in group.items}
    for _ in range(2):
        target = _allowed(reader, url, page.next_href)
        if not target:
            break
        current, following = _pagination(url), _pagination(target)
        if (
            not current[-1]
            or current[:-1] != following[:-1]
            or following[-1] != current[-1] + 1
        ):
            break
        url = target
        page = _listing(reader, url)
        other = _group(reader, url, title, page)
        if not other or other.source != group.source:
            break
        for product in other.items:
            items.setdefault(product.product_id, product)
    return replace(group, items=tuple(items.values()))


def discover_extended(reader: Reader, url: str) -> tuple[Group, ...]:
    return discover(reader, url, extended=True)


def discover(reader: Reader, url: str, *, extended: bool = False) -> tuple[Group, ...]:
    url = reader.validate(url)
    page = _listing(reader, url)
    path = urlsplit(url).path.strip("/")
    locale = bool(re.fullmatch(r"[a-z]{2}/[a-z]{2}", path))
    if not path or locale or re.search(r"(^|/)(products?|p|producto)/", path):
        groups: dict[str, Group] = {}
        attempted: set[str] = set()
        if not page.collections and ((not path and page.shopify) or locale):
            for link in sitemap_links(reader, urljoin(url, "/sitemap.xml")):
                if (locale and urlsplit(link).path.startswith(f"/{path}/c/")) or (
                    not locale
                    and re.fullmatch(r"/collections/[^/]+/?", urlsplit(link).path)
                ):
                    page.collections[link] = (
                        urlsplit(link).path.strip("/").split("/")[-1][:100]
                    )
                    if len(page.collections) == 5:
                        break
        for href, title in page.collections.items():
            target = _allowed(reader, url, href)
            if not target or target in attempted:
                continue
            if locale and not urlsplit(target).path.startswith(f"/{path}/"):
                continue
            attempted.add(target)
            group = _collection(
                reader, target, title or "Colección", _listing(reader, target), extended
            )
            if group:
                groups[target] = group
            if len(attempted) >= 5:
                break
        if groups:
            return tuple(groups.values())
    else:
        group = _collection(reader, url, path.split("/")[-1][:100], page, extended)
        if group:
            return (group,)
    raise ValueError("unsupported_store")


def _matches_variant(attrs: dict[str, str], variant: dict[str, str]) -> bool:
    for key in ("variant", "variant-id", "color", "sku", "size"):
        value = attrs.get("data-" + key)
        if value and value != variant.get(key.removesuffix("-id")):
            return False
    return True


class _Detail(Listing):
    """Sólo imágenes dentro de una galería identificada en la ficha."""

    def __init__(self, url: str):
        super().__init__()
        self.variant = dict(parse_qsl(urlsplit(url).query))
        self.gallery: list[View] = []
        self.stack: list[tuple[str, bool, bool]] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        super().handle_starttag(tag, attrs)
        a = {k: v or "" for k, v in attrs}
        _, inside, allowed = self.stack[-1] if self.stack else ("", False, True)
        marker = a.get("class", "") + " " + a.get("id", "")
        inside = (
            inside
            or "data-product-gallery" in a
            or "data-gallery" in a
            or "gallery" in marker.lower().split()
            or bool(re.search(r"\bproduct[-_]gallery\b", marker, re.I))
        )
        allowed = allowed and _matches_variant(a, self.variant)
        if tag in ("section", "div", "ul", "li", "figure", "picture", "a", "article"):
            self.stack.append((tag, inside, allowed))
        if tag == "img" and inside and allowed:
            src = _image(a)
            if src and not re.search(
                "logo|banner|placeholder|sprite|hover", src + " " + marker, re.I
            ):
                self.gallery.append(
                    View(src, _role(a.get("alt", ""), a.get("data-view", "")))
                )

    def handle_endtag(self, tag: str) -> None:
        super().handle_endtag(tag)
        if self.stack and self.stack[-1][0] == tag:
            self.stack.pop()


def _detail_nodes(node: Any) -> Iterator[dict[str, Any]]:
    if isinstance(node, list):
        for value in node:
            yield from _detail_nodes(value)
    elif isinstance(node, dict):
        if node.get("@type") == "Product":
            yield node
        for k in ("@graph", "mainEntity", "hasVariant"):
            if k in node:
                yield from _detail_nodes(node[k])


def _detail_views(reader: Reader, url: str) -> Iterator[View]:
    page = _Detail(url)
    page.feed(reader.fetch(url).decode("utf-8", "replace"))
    page.close()
    nodes: list[dict[str, Any]] = []
    for script in page.scripts:
        try:
            nodes.extend(_detail_nodes(json.loads(script)))
        except (ValueError, RecursionError):
            continue
    matched = []
    for node in nodes:
        href = node.get("url")
        if href is None:
            if len(nodes) != 1 or page.variant:
                continue
        elif not isinstance(href, str) or _allowed(reader, url, href) != url:
            continue
        if any(
            key in page.variant and key in node and str(node[key]) != page.variant[key]
            for key in ("sku", "color", "size")
        ):
            continue
        matched.append(node)
    if len(matched) == 1:
        raw = matched[0].get("image")
        for value in raw if isinstance(raw, list) else [raw]:
            yield _json_image(value)
    yield from page.gallery


def enrich(reader: Reader, group: Group) -> Group:
    """Hasta doce fichas de la muestra. Nunca cambia una principal ni su rol."""
    pool = sample(group.items)
    selected = (
        pool
        if len(pool) <= 12
        else tuple(pool[i * (len(pool) - 1) // 11] for i in range(12))
    )
    updated = {}
    for product in selected:
        views = list(product.views)
        if len(views) >= 5:
            continue
        seen = {product.image_url, *(v.image_url for v in views)}
        url = reader.validate(product.product_url)
        try:
            for view in _detail_views(reader, url):
                image = _allowed(reader, url, view.image_url, image=True)
                if image and image not in seen:
                    views.append(View(image, view.role))
                    seen.add(image)
                    if len(views) == 5:
                        break
        except ValueError as exc:
            if str(exc) not in {
                "unavailable",
                "resource_timeout",
                "resource_too_large",
            }:
                raise
        updated[product.product_id] = replace(product, views=tuple(views))
    return replace(
        group, items=tuple(updated.get(p.product_id, p) for p in group.items)
    )
