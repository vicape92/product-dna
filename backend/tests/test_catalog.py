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
