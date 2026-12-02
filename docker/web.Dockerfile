# Web image: FastAPI API + the built React front end, one process.
# Multi-arch (linux/amd64 + linux/arm64), non-root, read-only root filesystem (writes nothing).
ARG PYTHON=3.14

# The front end is plain static files, so it is built once on the build machine's own arch.
FROM --platform=$BUILDPLATFORM node:22-bookworm-slim AS front
WORKDIR /web
COPY web/package.json web/package-lock.json ./
RUN --mount=type=cache,target=/root/.npm npm ci --no-audit --no-fund
COPY web/ ./
RUN npm run build

FROM python:${PYTHON}-slim-bookworm AS build
COPY --from=ghcr.io/astral-sh/uv:0.11.14 /uv /bin/uv
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy UV_PYTHON_DOWNLOADS=never
WORKDIR /app
COPY pyproject.toml uv.lock README.md LICENSE ./
RUN --mount=type=cache,target=/root/.cache/uv uv sync --locked --no-dev --no-install-project
COPY src ./src
RUN --mount=type=cache,target=/root/.cache/uv uv sync --locked --no-dev --no-editable

FROM python:${PYTHON}-slim-bookworm
RUN useradd --system --uid 10001 --no-create-home web
COPY --from=build /app/.venv /app/.venv
COPY --from=front /web/dist /app/static
ENV PATH=/app/.venv/bin:$PATH PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 \
    STATIC_DIR=/app/static PORT=8080
WORKDIR /app
USER 10001
EXPOSE 8080
# Ready = a build is loaded and the database answers (Sablier waits for this).
HEALTHCHECK --interval=2s --timeout=3s --retries=45 \
  CMD ["python", "-c", "import urllib.request as u; u.urlopen('http://127.0.0.1:8080/health', timeout=2)"]
LABEL org.opencontainers.image.source=https://github.com/Mathuverse/mtl-parking \
      org.opencontainers.image.licenses=MIT \
      org.opencontainers.image.description="mtl-parking web: can I park here? API and map"
# One worker: the rule catalog is held in memory (ADR 7). No access log from uvicorn: the app
# logs requests itself, without IP addresses or query strings.
CMD ["uvicorn", "mtl_parking.web.app:app", "--host", "0.0.0.0", "--port", "8080", "--workers", "1", "--no-access-log", "--no-server-header"]
