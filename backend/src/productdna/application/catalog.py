from dataclasses import dataclass
from typing import Literal, Protocol

type Role = Literal["full", "detail", "model", "unknown"]


class Reader(Protocol):
    def validate(self, url: str, *, image: bool = False) -> str: ...
    def fetch(self, url: str, *, image: bool = False) -> bytes: ...


@dataclass(frozen=True)
class View:
    image_url: str
    role: Role = "unknown"


@dataclass(frozen=True)
class Product:
    product_id: str
    product_url: str
    image_url: str
    role: Role = "unknown"
    views: tuple[View, ...] = ()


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


def gallery(items: tuple[Product, ...]) -> list[tuple[Product, View, bool]]:
    """Reserva vistas por intención antes de descargar o conocer la calidad."""
    pool = sample(items)
    extra: dict[str, list[View]] = {}
    for product in pool:
        by_role: dict[str, View] = {}
        for v in product.views:
            if v.role != product.role or v.role == "unknown":
                by_role.setdefault(v.role, v)
        extra[product.product_id] = [
            by_role[r] for r in ("full", "detail", "model", "unknown") if r in by_role
        ]
    # Cubrir entre diez y treinta fichas si el listado tiene suficientes.
    count = len(pool)
    while count > 10:
        candidates = [pool[i * (len(pool) - 1) // (count - 1)] for i in range(count)]
        if sum(1 + len(extra[p.product_id]) for p in candidates) <= 30:
            break
        count -= 1
    chosen = (
        pool
        if count == len(pool)
        else tuple(pool[i * (len(pool) - 1) // (count - 1)] for i in range(count))
    )
    plan = [(p, View(p.image_url, p.role), True) for p in chosen]
    for index in range(4):
        for p in chosen:
            views = extra[p.product_id]
            if index < len(views) and len(plan) < 30:
                plan.append((p, views[index], False))
    return plan
