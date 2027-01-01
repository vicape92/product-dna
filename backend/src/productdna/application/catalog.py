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


def reference_ids(products: list[str]) -> frozenset[str]:
    ordered = sorted(set(products))
    n = len(ordered)
    if n <= 8:
        return frozenset(ordered)
    k = min(12, max(8, n // 2))
    return frozenset(ordered[i * (n - 1) // (k - 1)] for i in range(k))


def gallery(
    items: tuple[Product, ...], limit: int = 30
) -> list[tuple[Product, View, bool]]:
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
    while count > min(10, limit):
        candidates = [pool[i * (len(pool) - 1) // (count - 1)] for i in range(count)]
        if sum(1 + len(extra[p.product_id]) for p in candidates) <= limit:
            break
        count -= 1
    if limit == 30 and count == 15 and len(pool) >= 16:
        count = 16
    chosen = (
        pool
        if count == len(pool)
        else tuple(pool[i * (len(pool) - 1) // (count - 1)] for i in range(count))
    )
    plan = [(p, View(p.image_url, p.role), True) for p in chosen]
    ids = reference_ids([p.product_id for p in chosen])
    by_phase = sorted(chosen, key=lambda p: p.product_id not in ids)
    for index in range(4):
        for p in by_phase:
            views = extra[p.product_id]
            if index < len(views) and len(plan) < limit:
                plan.append((p, views[index], False))
    return plan
