"""Segmentación visual-v0.1. Las entradas externas pasan por segment_evidence."""

import subprocess
import sys
from dataclasses import replace
from pathlib import Path

from pydantic import BaseModel, ConfigDict

from productdna.domain.profiles import FrameExclusion
from productdna.domain.scoring import Exclusion, Measurement, Point

MAX_BYTES = 8 * 1024**2
type Result = Measurement | Exclusion
type Evidence = tuple[Result, bytes, list[Point]]


class WorkerOutput(BaseModel):
    model_config = ConfigDict(
        ser_json_bytes="base64", val_json_bytes="base64", allow_inf_nan=False
    )
    result: Result
    frame: tuple[int, int] | None = None
    thumbnail: bytes = b""
    contour: list[Point] = []


def segment(product_id: str, data: bytes) -> Result:
    """Variante local para fixtures de confianza."""
    from .vision_processing import analyze

    return analyze(product_id, data).result


def segment_isolated(product_id: str, data: bytes) -> Result:
    return segment_evidence(product_id, data)[0]


def segment_evidence(
    product_id: str, data: bytes, *, include_review: bool = False
) -> Evidence:
    if len(data) > MAX_BYTES:
        return Exclusion(product_id, "image_too_large"), b"", []
    try:
        completed = subprocess.run(
            [sys.executable, "-m", "productdna.infrastructure.vision_worker"],
            cwd=Path(__file__).resolve().parents[2],
            env={"OPENBLAS_NUM_THREADS": "1", "OMP_NUM_THREADS": "1"},
            input=data,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            timeout=10,
            check=True,
        )
        output = WorkerOutput.model_validate_json(completed.stdout)
    except subprocess.TimeoutExpired:
        return Exclusion(product_id, "decoder_timeout"), b"", []
    except (subprocess.CalledProcessError, ValueError, OSError):
        return Exclusion(product_id, "decoder_failed"), b"", []

    if output.frame and isinstance(output.result, Exclusion):
        return (
            FrameExclusion(product_id, output.result.reason, *output.frame),
            output.thumbnail if include_review else b"",
            [],
        )
    return (
        replace(output.result, product_id=product_id),
        output.thumbnail,
        output.contour,
    )
