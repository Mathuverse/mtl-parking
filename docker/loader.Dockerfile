# Batch loader image: download -> validate -> stage into PostGIS.
# Multi-arch (linux/amd64 + linux/arm64), non-root, works with a read-only root filesystem
# (it only writes to the raw data folder, mounted at /data/raw).
ARG PYTHON=3.14
FROM python:${PYTHON}-slim-bookworm AS build
COPY --from=ghcr.io/astral-sh/uv:0.11.14 /uv /bin/uv
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy UV_PYTHON_DOWNLOADS=never
WORKDIR /app
COPY pyproject.toml uv.lock README.md LICENSE ./
RUN --mount=type=cache,target=/root/.cache/uv uv sync --locked --no-dev --no-install-project
COPY src ./src
RUN --mount=type=cache,target=/root/.cache/uv uv sync --locked --no-dev --no-editable

FROM python:${PYTHON}-slim-bookworm
RUN useradd --system --uid 10001 --no-create-home loader && mkdir -p /data/raw && chown 10001 /data/raw
COPY --from=build /app/.venv /app/.venv
ENV PATH=/app/.venv/bin:$PATH PYTHONDONTWRITEBYTECODE=1 RAW_DATA_DIR=/data/raw
USER 10001
LABEL org.opencontainers.image.source=https://github.com/Mathuverse/mtl-parking \
      org.opencontainers.image.licenses=MIT \
      org.opencontainers.image.description="mtl-parking loader: Montréal parking-sign open data into PostGIS"
ENTRYPOINT ["mtl-parking-loader"]
CMD ["all"]
