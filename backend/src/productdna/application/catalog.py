from dataclasses import dataclass
from typing import Protocol


class Reader(Protocol):
    def validate(self, url: str, *, image: bool = False) -> str: ...
    def fetch(self, url: str, *, image: bool = False) -> bytes: ...


@dataclass(frozen=True)
class Product:
    product_id: str
    product_url: str
    image_url: str


@dataclass(frozen=True)
class Group:
    group_id: str
    title: str
    source: str
    items: tuple[Product, ...]


def sample(items: tuple[Product, ...]) -> tuple[Product, ...]:
    ordered = sorted(items, key=lambda p: p.product_id)
    n = len(ordered)
    if n <= 30:
        return tuple(ordered)
    return tuple(ordered[i * (n - 1) // 29] for i in range(30))
