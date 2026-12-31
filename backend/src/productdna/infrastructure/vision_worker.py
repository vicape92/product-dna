"""Proceso Linux desechable. Aplicar límites antes de importar los códecs."""

import resource
import sys


def main() -> None:
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    resource.setrlimit(resource.RLIMIT_AS, (1536 * 1024**2,) * 2)
    resource.setrlimit(resource.RLIMIT_CPU, (8, 8))
    import cv2

    from .vision import MAX_BYTES
    from .vision_processing import analyze

    cv2.setNumThreads(1)
    output = analyze("", sys.stdin.buffer.read(MAX_BYTES + 1))
    sys.stdout.write(output.model_dump_json())


if __name__ == "__main__":
    main()
