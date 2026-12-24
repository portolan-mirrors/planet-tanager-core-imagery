#!/usr/bin/env python3
"""Every collection's items exist, and every scene has a Zarr store for each Planet HDF5 file.

Fails when a collection lists no items, when an item link has no item file, or when an item
has an HDF5 `source` asset without the matching `<product>_zarr` asset. Offline.

Run: python3 tests/test_items.py
"""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CAT = ROOT / "catalog"
ZARR = "application/vnd.zarr; version=3"

errors, items = [], 0
root = json.loads((CAT / "catalog.json").read_text())
children = [link for link in root["links"] if link["rel"] == "child"]
# The configured collections are the expected set, whatever is on disk.
cfg = (ROOT / "tools" / "catalog_config.yaml").read_text()
try:
    import yaml
    listed = {c.get("id", p) for p, c in yaml.safe_load(cfg)["collections"].items()}
except ImportError:
    raise SystemExit("test_items.py needs PyYAML")
linked = {link["href"].split("/")[1] for link in children}
if not children:
    errors.append("the root catalog links no collections")
for missing in sorted(listed - linked):
    errors.append(f"{missing} is configured but the root catalog does not link it")
for orphan in sorted({p.parent.name for p in CAT.glob("*/collection.json")} - linked):
    errors.append(f"{orphan}/collection.json is on disk but the root catalog does not link it")
for extra in sorted(linked - listed):
    errors.append(f"the root catalog links {extra}, which tools/catalog_config.yaml does not list")
for child in children:
    path = CAT / child["href"]
    col = json.loads(path.read_text())
    links = [link for link in col["links"] if link["rel"] == "item"]
    if not links:
        errors.append(f"{col['id']}: no items")
    for link in links:
        f = path.parent / link["href"]
        if not f.exists():
            errors.append(f"{col['id']}: missing {link['href']} (run tools/build_catalog.py)")
            continue
        it = json.loads(f.read_text())
        items += 1
        zarrs = {k for k, a in it["assets"].items() if a["type"] == ZARR}
        if not zarrs:
            errors.append(f"{it['id']}: no Zarr asset")
        for k, a in it["assets"].items():
            if a["type"] == "application/x-hdf5":
                want = k.removesuffix("_hdf5") + "_zarr"
                if want not in zarrs:
                    errors.append(f"{it['id']}: {k} has no {want}")
                if a.get("roles") != ["source"]:
                    errors.append(f"{it['id']}: {k} should have the source role")

if not items:
    errors.append("no items checked")
for e in errors:
    print(f"error  {e}")
if errors:
    raise SystemExit(1)
print(f"OK: {items} items, each with a Zarr store per HDF5 file")
