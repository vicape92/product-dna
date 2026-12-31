"""Regenerar desde frontend con ../backend/.venv/bin/python tests/generate_example.py."""

import json
from dataclasses import asdict
from pathlib import Path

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
data = {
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
