"""Regenerar desde frontend con ../backend/.venv/bin/python tests/generate_example.py."""

import json
from dataclasses import asdict
from pathlib import Path

from productdna.application.diagnostics import diagnose, reference_ids
from productdna.domain.profiles import Photo, FrameExclusion
from productdna.domain.scoring import Exclusion, Measurement, score

# Lienzos cuadrados sintéticos de 1 500 px. Coordenadas en centésimas.
rows = []
for i, size in enumerate(
    [78, 76, 80, 78, 74, 82, 48, 78, 80, 78, 76, 78, 76, 80, 78, 78, 78, 78], 1
):
    x = (100 - size) // 2 + {5: -7, 11: 6}.get(i, 0)
    y = (100 - size) // 2
    box = (15 * x, 15 * y, 15 * (x + size), 15 * (y + size))
    rows.append(Measurement(f"p{i}", 1500, 1500, box, (100, 0, 0), 0))

excluded = [
    Exclusion(f"p{i}", reason)
    for i, reason in enumerate(["unavailable"] * 2 + ["person"] * 3 + ["duplicate"], 19)
]
report = score([*rows, *excluded])
# Ejemplo de diagnóstico sobre un subconjunto y sus vistas secundarias.
photos = [Photo(f"p{i}", m.product_id, "full", m) for i, m in enumerate(rows, 1)]
ids = reference_ids([m.product_id for m in rows])
held = [m.product_id for m in rows if m.product_id not in ids]
for i, pid in enumerate([held[0], *sorted(ids)[:8]], 19):
    photos.append(
        Photo(f"p{i}", pid, "detail", FrameExclusion(pid, "edge_contact", 1500, 1500))
    )
photos.append(
    Photo(
        "p28", held[1], "unknown", FrameExclusion(held[1], "edge_contact", 1500, 1500)
    )
)
data = {
    "diagnostics": diagnose(photos, None, lambda: False),
    **asdict(report),
    "excluded_by_reason": report.excluded_by_reason,
    "counts": {"discovered": 24, "selected": 24, "valid": 18, "excluded": 6},
    "category": "Bolsos",
    "source": "Ilustraciones sintéticas",
    "measurements": [
        {
            "product_id": row.product_id,
            "width_px": 1500,
            "height_px": 1500,
            "box": [v / 1500 for v in row.box_px],
        }
        for row in rows
    ],
}
Path("src/features/example.json").write_text(json.dumps(data, indent=2) + "\n")
