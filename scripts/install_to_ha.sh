#!/usr/bin/env bash
# Sync local custom component into the running Home Assistant container.
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
SRC="$ROOT/custom_components/person_room_tracker"
CONTAINER="${HA_CONTAINER:-homeassistant}"
DEST="/config/custom_components/person_room_tracker"

if ! docker ps --format '{{.Names}}' | grep -qx "$CONTAINER"; then
  echo "Container '$CONTAINER' is not running." >&2
  exit 1
fi

echo "Installing $SRC -> $CONTAINER:$DEST"
docker exec "$CONTAINER" rm -rf "$DEST"
docker cp "$SRC" "$CONTAINER:$DEST"
echo "Done. Restart Home Assistant to load changes:"
echo "  docker restart $CONTAINER"
