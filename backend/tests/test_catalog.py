from pathlib import Path
from urllib.parse import urlsplit

import pytest

from productdna.application.catalog import sample
from productdna.infrastructure.catalog import discover, sitemap_links

ROOT = "https://shop.example/"


def fixture(name: str) -> str:
    return (Path(__file__).parent / "fixtures" / name).read_text()


class Reader:
    def __init__(self, pages: dict[str, str]):
        self.pages = pages
        self.calls: list[str] = []

    def validate(self, url: str, *, image: bool = False) -> str:
        if not url.startswith(ROOT):
            raise ValueError("invalid_host")
        return url

    def fetch(self, url: str, *, image: bool = False) -> bytes:
        self.calls.append(url)
        return self.pages[urlsplit(self.validate(url)).path].encode()


def test_collections_and_canonical_cards() -> None:
    reader = Reader(
        {
            "/": fixture("home.html"),
            "/collections/bags": fixture("collections-bags.html"),
            "/collections/shoes": '<a href="/products/s"><img src="/s.jpg"></a>',
        }
    )
    groups = discover(reader, ROOT)
    assert [g.title for g in groups] == ["Bolsos", "Zapatos"]
    (item,) = groups[0].items
    assert item.product_url == ROOT + "products/b?variant=2"
    assert item.image_url == ROOT + "big.jpg"


def test_jsonld_and_sampling() -> None:
    import json

    data = {
        "@graph": [
            {
                "@type": "ItemList",
                "itemListElement": [
                    {
                        "item": {
                            "@type": "Product",
                            "url": f"/p/{i}",
                            "image": [{"url": f"/{i}.png"}],
                        }
                    }
                    for i in range(70)
                ],
            }
        ]
    }
    (group,) = discover(
        Reader(
            {"/bags": f'<script type="application/ld+json">{json.dumps(data)}</script>'}
        ),
        ROOT + "bags",
    )
    ordered = sorted(group.items, key=lambda x: x.product_id)
    assert sample(group.items) == tuple(ordered[i * 69 // 29] for i in range(30))


def test_nested_sitemap() -> None:
    reader = Reader(
        {
            "/sitemap.xml": fixture("sitemap.xml"),
            "/products.xml": fixture("products.xml"),
        }
    )
    assert sitemap_links(reader, ROOT + "sitemap.xml") == [ROOT + "products/1"]
    reader.pages["/sitemap.xml"] = "<!DOCTYPE root><urlset/>"
    with pytest.raises(ValueError):
        sitemap_links(reader, ROOT + "sitemap.xml")


@pytest.mark.parametrize(
    "html", ["<script>run()</script>", '<a href="/about"><img src="/logo.png"></a>']
)
def test_unsupported(html: str) -> None:
    with pytest.raises(ValueError, match="unsupported_store"):
        discover(Reader({"/": html}), ROOT)


def test_shopify_uses_only_collection_sitemap_links() -> None:
    reader = Reader(
        {
            "/": '<meta name="generator" content="Shopify">',
            "/sitemap.xml": (
                "<urlset><url><loc>/products/not-a-category</loc></url>"
                "<url><loc>/collections/bags</loc></url></urlset>"
            ),
            "/collections/bags": fixture("collections-bags.html"),
        }
    )
    (group,) = discover(reader, ROOT)
    assert len(group.items) == 1
    assert reader.calls == [ROOT, ROOT + "sitemap.xml", ROOT + "collections/bags"]


def test_relative_product_link() -> None:
    reader = Reader({"/bags": '<a href="products/bag"><img src="photo.jpg"></a>'})
    (group,) = discover(reader, ROOT + "bags")
    assert group.items[0].product_url == ROOT + "products/bag"


def test_gallery_keeps_first_and_separates_variants() -> None:
    html = """
    <a href="/products/b?variant=red&utm_source=x">
      <img alt="Detalle del cierre" src="/detail.jpg">
      <img data-view="full" srcset="/sm.jpg 100w, /big.jpg 1200w">
      <img data-view="full" src="/detail.jpg">
      <img alt="On model" src="/hover.jpg">
      <img alt="Vista completa" src="https://invalid.example/photo">
    </a>
    <a href="/products/b?variant=red">
      <img src="/big.jpg">
      <img alt="Bolso con modelo" src="/model.jpg">
    </a>
    <a href="/products/b?variant=blue"><img src="/blue.jpg"></a>"""
    reader = Reader({"/bags": html})
    (group,) = discover(reader, ROOT + "bags")
    red, blue = group.items
    assert (red.image_url, red.role) == (ROOT + "detail.jpg", "detail")
    assert [(v.image_url, v.role) for v in red.views] == [
        (ROOT + "big.jpg", "full"),
        (ROOT + "model.jpg", "model"),
    ]
    assert blue.role == "unknown" and not blue.views
    assert reader.calls == [ROOT + "bags"]


def test_variant_metadata_and_gallery_limit() -> None:
    html = '<a href="/p/a" data-variant-id="red"><img src="/a.jpg"></a>'
    html += '<a href="/p/a" data-variant-id="blue"><img src="/b.jpg"></a>'
    html += '<a href="/p/a" data-variant-id="red">'
    html += "".join(f'<img src="/{i}.jpg">' for i in range(10)) + "</a>"
    (group,) = discover(Reader({"/bags": html}), ROOT + "bags")
    (item,) = group.items
    assert [v.image_url for v in item.views] == [ROOT + f"{i}.jpg" for i in range(5)]


@pytest.mark.parametrize(
    ("attrs", "expected"),
    [
        ('alt="Bolso modelo 42 con detalles de piel"', "unknown"),
        ('alt="VISTA COMPLETA del bolso"', "full"),
        ('alt="Close-up of the zip"', "detail"),
        ('data-view="on-model"', "model"),
        ('alt="Model wearing a bag"', "model"),
        ('data-view="detail" alt="Vista completa"', "unknown"),
        ('class="full" alt="Vista 1"', "unknown"),
    ],
)
def test_role_needs_unambiguous_metadata(attrs: str, expected: str) -> None:
    html = f'<a href="/p/a"><img src="/detail-model.jpg" {attrs}></a>'
    (group,) = discover(Reader({"/bags": html}), ROOT + "bags")
    assert group.items[0].role == expected


def test_jsonld_gallery_does_not_absorb_variants() -> None:
    html = """<script type="application/ld+json">
    {"@type":"ItemList", "itemListElement":[
      {"@type":"ProductGroup", "url":"/p/a", "image":[
        {"url":"/a.jpg", "caption":"On model"},
        {"url":"/b.jpg", "description":"Close up"},
        "/c.jpg"
      ], "hasVariant":[
        {"@type":"Product", "url":"/p/a", "image":"/other.jpg"}
      ]}
    ]}</script>"""
    (group,) = discover(Reader({"/bags": html}), ROOT + "bags")
    (item,) = group.items
    assert (item.image_url, item.role) == (ROOT + "a.jpg", "model")
    assert [(v.image_url, v.role) for v in item.views] == [
        (ROOT + "b.jpg", "detail"),
        (ROOT + "c.jpg", "unknown"),
    ]


def test_product_description_does_not_imply_crop() -> None:
    html = '<a href="/p/a"><img src="/a.jpg" alt="Bolso con detalle de piel"></a>'
    (group,) = discover(Reader({"/bags": html}), ROOT + "bags")
    assert group.items[0].role == "unknown"
