#!/usr/bin/env bash
# Reload the city into the homelab's Postgres: download on this Mac (the homelab's demos network
# has no internet), then validate, stage and rebuild the curb stretches from a container on that
# network. One command; a failed run leaves the previous data in place (ADR 2).
#
#   scripts/homelab-load.sh [LOADER_IMAGE]
#
# Default image: the one CI publishes from main. `make homelab-load` passes a local build.
set -euo pipefail
export PATH="$HOME/.local/bin:/opt/homebrew/bin:/usr/local/bin:$PATH"
cd "$(dirname "$0")/.."
IMAGE="${1:-ghcr.io/mathuverse/mtl-parking-loader:main}"
HOMELAB="${HOMELAB:-$HOME/homelab}"

echo "== $(date -u +%FT%TZ) load with $IMAGE"
[[ "$IMAGE" == ghcr.io/* ]] && docker pull --quiet "$IMAGE"
uv run --no-dev mtl-parking-loader download
docker run --rm --network homelab_demos --read-only --cap-drop ALL \
  --security-opt no-new-privileges:true --memory 1g --cpus 1 \
  -v "$PWD/data/raw:/data/raw:ro" \
  -v "$HOMELAB/secrets/pg_parking_password:/run/secrets/pg_parking_password:ro" \
  -e DATABASE_URL=postgresql://parking@postgres:5432/parking \
  -e DATABASE_PASSWORD_FILE=/run/secrets/pg_parking_password \
  "$IMAGE" stage
echo "== $(date -u +%FT%TZ) done"
