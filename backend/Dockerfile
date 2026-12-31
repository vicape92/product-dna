FROM python:3.12.14-slim-bookworm AS base
WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    OPENBLAS_NUM_THREADS=1 \
    OMP_NUM_THREADS=1 \
    DATA_DIR=/data \
    PATH="/app/.venv/bin:$PATH"

# La rueda headless de OpenCV usa libstdc++ y no necesita X11.
RUN apt-get update && apt-get install -y --no-install-recommends libstdc++6 ca-certificates \
    && rm -rf /var/lib/apt/lists/*

FROM base AS build
ENV SSL_CERT_FILE=/etc/ssl/certs/ca-certificates.crt
COPY --from=ghcr.io/astral-sh/uv:0.13.9 /uv /usr/local/bin/uv
COPY pyproject.toml uv.lock ./
RUN --mount=type=secret,id=build_ca,target=/etc/ssl/certs/ca-certificates.crt \
    uv sync --locked --no-dev --no-install-project --no-cache
COPY src/ src/
RUN --mount=type=secret,id=build_ca,target=/etc/ssl/certs/ca-certificates.crt \
    uv sync --locked --no-dev --no-editable --no-cache

FROM base AS runtime
COPY --from=build /app/.venv /app/.venv
RUN groupadd --gid 10001 productdna \
    && useradd --uid 10001 --gid 10001 --no-create-home --shell /usr/sbin/nologin productdna \
    && install -d -m 0700 -o 10001 -g 10001 /data
USER 10001:10001
RUN python -c "import cv2, productdna, uvicorn"
EXPOSE 8000
CMD ["uvicorn", "productdna.bootstrap:create_app", "--factory", "--host", "0.0.0.0", "--port", "8000", "--workers", "1", "--no-access-log", "--no-proxy-headers"]
