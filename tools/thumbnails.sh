#!/usr/bin/env bash
# Render each collection's thumbnail with the portolan-thumbnails skill scripts (chiitiler).
# Usage: SKILL=<portolan-thumbnails skill dir> PORT=<chiitiler port> tools/thumbnails.sh [collection ...]
# Framing: strategy A (full extent) with --max-context 99, because the scenes are scattered points
# at world scale. Basemap: Esri World Light Gray Base. A render that fails the blank probe is
# discarded and the previous thumbnail kept. Review every image after a manual run; the
# scheduled sync relies on the probe alone.
set -euo pipefail
cd "$(dirname "$0")/.."
: "${SKILL:?set SKILL to the portolan-thumbnails skill directory}"
export PORT="${PORT:-13579}" WORK="${WORK:-/tmp/portolan-thumbs}"
export BASEMAP_URL='https://services.arcgisonline.com/ArcGIS/rest/services/Canvas/World_Light_Gray_Base/MapServer/tile/{z}/{y}/{x}'
export BASEMAP_OPACITY="${BASEMAP_OPACITY:-0.8}"
mkdir -p "$WORK"
missing=0
cols=("$@")
# By default the collections with a map thumbnail: those not in visuals.contact_sheets, whose
# thumbnails tools/contact_sheet.py draws.
if [ ${#cols[@]} -eq 0 ]; then
  # A plain assignment, so set -e stops the script when the list cannot be read.
  list=$(python3 -c '
import yaml
c = yaml.safe_load(open("tools/catalog_config.yaml"))
for pid, cc in c["collections"].items():
    if cc.get("id", pid) not in c["visuals"]["contact_sheets"]:
        print(cc.get("id", pid))')
  mapfile -t cols <<<"$list"
  [ -n "${cols[0]:-}" ] || { echo "no map-thumbnail collections in tools/catalog_config.yaml" >&2; exit 1; }
fi
for c in "${cols[@]}"; do
  bbox=$(python3 "$SKILL/scripts/read_collection.py" "catalog/$c/" | python3 -c "import json,sys; print(json.load(sys.stdin)['bbox'])")
  framed=$(python3 "$SKILL/scripts/frame.py" --bbox "$bbox" --size 1024 --max-context 99 | python3 -c "import json,sys; print(json.load(sys.stdin)['bbox'])")
  echo "$c $framed"
  prev="$WORK/$c-previous.png"
  rm -f "$prev"
  if [ -f "catalog/$c/thumbnail.png" ]; then cp "catalog/$c/thumbnail.png" "$prev"; fi
  out=$(bash "$SKILL/scripts/render_one.sh" "catalog/$c/" "$framed" png 1024 || true)
  echo "$out"
  # Keep a render only when it passes the skill's blank probe; otherwise restore the last one.
  if ! grep -q "gate1=PASS" <<<"$out"; then
    echo "$c: render rejected, keeping the previous thumbnail" >&2
    if [ -f "$prev" ]; then cp "$prev" "catalog/$c/thumbnail.png"
    else rm -f "catalog/$c/thumbnail.png"; echo "$c: no previous thumbnail either" >&2; missing=1; fi
  fi
done
exit "$missing"
