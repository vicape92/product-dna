from pathlib import Path
from urllib.parse import urlsplit

import pytest

from productdna.application.catalog import sample
from productdna.infrastructure.catalog import discover, enrich, sitemap_links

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


def test_locale_home_category_and_pagination() -> None:
    base = "/es/es/c/mujer/bolsos"

    class Pages(Reader):
        def fetch(self, url: str, *, image: bool = False) -> bytes:
            self.calls.append(self.validate(url))
            return self.pages[url.removeprefix(ROOT)].encode()

    reader = Pages({"es/es": f'<a href="{base}">Bolsos</a>'})
    for i in range(1, 4):
        reader.pages[base[1:] + ("?page=" + str(i) if i > 1 else "")] = (
            f'<a href="/es/es/p/bag/{i}"><img src="/{i}.jpg"></a>'
            '<a href="/es/es/p/bag/1"><img src="/1.jpg"></a>'
            f'<link rel="next" href="?page={i + 1}">'
        )
    (group,) = discover(reader, ROOT + "es/es", extended=True)
    assert group.title == "Bolsos"
    assert [p.image_url for p in group.items] == [
        ROOT + f"{i}.jpg" for i in range(1, 4)
    ]
    assert len(reader.calls) == 4


@pytest.mark.parametrize(
    "target",
    ["/other?page=2", "?page=2&color=red", "?page=1", "https://other.example/?page=2"],
)
def test_bad_next(target: str) -> None:
    reader = Reader(
        {
            "/bags": '<a href="/p/a"><img src="/a.jpg"></a>'
            + f'<a rel="next" href="{target}">Next</a>'
        }
    )
    discover(reader, ROOT + "bags", extended=True)
    assert reader.calls == [ROOT + "bags"]


def test_locale_map_only_same_locale_categories() -> None:
    reader = Reader(
        {
            "/es/es/": "",
            "/sitemap.xml": """<urlset>
    <url><loc>/es/es/p/unrelated</loc></url><url><loc>/fr/fr/c/mode</loc></url>
    <url><loc>/es/es/c/mujer/moda</loc></url></urlset>""",
            "/es/es/c/mujer/moda": '<a href="/es/es/p/item"><img src="/1.jpg"></a>',
        }
    )
    (group,) = discover(reader, ROOT + "es/es/")
    assert group.title == "moda"


def test_enrichment_preserves_main_and_variant() -> None:
    reader = Reader(
        {
            "/bags": '<a href="/p/item?variant=red"><img src="/a.jpg"></a>',
            "/p/item": """<script type="application/ld+json">
    {"@graph":[{"@type":"Product","url":"/p/item?variant=blue","image":"/blue.jpg"},
    {"@type":"Product","url":"/p/item?variant=red","image":["/a.jpg",
    {"contentUrl":"/b.jpg","caption":"Detalle del asa"}]}]}</script>
    <div class="product-gallery" data-variant="red">
      <figure><img src="/c.jpg" data-view="full"></figure>
      <img src="/blue2.jpg" data-variant="blue">
      <img src="https://invalid.example/d.jpg">
    </div><img src="/other.jpg">""",
        }
    )
    (group,) = discover(reader, ROOT + "bags")
    (item,) = enrich(reader, group).items
    assert item.image_url == ROOT + "a.jpg" and group.items[0].views == ()
    assert [(v.image_url, v.role) for v in item.views] == [
        (ROOT + "b.jpg", "detail"),
        (ROOT + "c.jpg", "full"),
    ]


def test_enrich_limit_and_denial() -> None:
    reader = Reader(
        {
            "/bags": "".join(
                f'<a href="/p/{i}"><img src="/{i}.jpg"></a>' for i in range(40)
            )
        }
    )
    reader.pages.update(
        {
            f"/p/{i}": '<script type="application/ld+json">'
            '{"@type":"Product","image":"/view.jpg"}</script>'
            for i in range(40)
        }
    )
    (group,) = discover(reader, ROOT + "bags")
    updated = enrich(reader, group)
    assert sum(bool(p.views) for p in updated.items) == 12
    assert len(reader.calls) == 13

    class Denied(Reader):
        def fetch(self, url: str, *, image: bool = False) -> bytes:
            self.calls.append(url)
            raise ValueError("access_denied")

    denied = Denied({})
    with pytest.raises(ValueError, match="access_denied"):
        enrich(denied, group)
    assert len(denied.calls) == 1


def test_basic_discovery_never_follows_next() -> None:
    reader = Reader(
        {
            "/bags": '<a href="/p/a"><img src="/a.jpg"></a>'
            '<a rel="next" href="?page=2">Next</a>'
        }
    )
    discover(reader, ROOT + "bags")
    assert reader.calls == [ROOT + "bags"]


def test_enrichment_rejects_ambiguous_variant() -> None:
    reader = Reader(
        {
            "/bags": '<a href="/p/item"><img src="/a.jpg"></a>',
            "/p/item": """<script type="application/ld+json">
    {"@type":"ProductGroup","hasVariant":[
       {"@type":"Product","url":"/p/item","sku":"red","image":"/red.jpg"},
       {"@type":"Product","url":"/p/item","sku":"blue","image":"/blue.jpg"}
    ]}</script>""",
        }
    )
    (group,) = discover(reader, ROOT + "bags")
    assert enrich(reader, group) == group
