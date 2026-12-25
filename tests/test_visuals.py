#!/usr/bin/env python3
"""The scene map images and the overviews built from them.

Unit checks of tools/scene_visuals.py (the stretch, the level choice, when a table row is
current), then checks of the generated catalog:
  * every item has a `visual` asset: an RGBA COG in EPSG:3857, at most max_side pixels a side,
    with the roles visual and overview, so a browser prefers it to Planet's UTM `ortho_visual`
    and to the PlanetScope `recent_monthly_mosaic`;
  * every collection's `overview` asset names the pixel size configured for it;
  * unless CI_LIGHT is set (a checkout without the images), each image is on disk with the
    item's file:size.
Offline. Run: python3 tests/test_visuals.py
"""
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import scene_visuals as sv  # noqa: E402

CAT = ROOT / "catalog"
CI_LIGHT = os.environ.get("CI_LIGHT") == "1"
errors = []


def check(ok, msg):
    if not ok:
        errors.append(msg)


# ---- units ----
try:
    import numpy as np
except ImportError:
    np = None
if np is not None:
    b = sv.to_bytes(np.array([[np.nan, 0.0, 0.15, 0.3, 0.9]]), 0.3, 1.6)
    check(list(b[0][[1, 3, 4]]) == [1, 255, 255], f"to_bytes ends: {b}")
    check(1 < b[0][2] < 255 and b[0][2] > 128, f"to_bytes gamma lifts mid-tones: {b}")
    check(b[0][0] == 1, "to_bytes maps no value to 1; the caller zeroes it with alpha")
layout = [{"spatial:transform": [30.0]}, {"spatial:transform": [60.0]}, {"spatial:transform": [120.0]}]
check(sv.pick_level(layout, 30.0) is layout[0], "pick_level at the native pixel")
check(sv.pick_level(layout, 100.0) is layout[1], "pick_level never takes a level coarser than the target")
check(sv.pick_level(layout, 10.0) is layout[0], "pick_level below the native pixel")
item = {"id": "20250101_000000_00_4001", "assets": {"ortho_sr_zarr": {"href": "https://x/a.zarr"},
                                                   "ortho_visual": {"href": "https://x/v.tif", "file:checksum": "c"}}}
row = {"method": "sr", "source": "https://x/a.zarr", "source_checksum": "", "version": sv.visual_version("fire")}
check(sv.is_current(row, "fire", item), "a row of the item's store and settings is current")
check(not sv.is_current({**row, "source": "https://x/b.zarr"}, "fire", item), "another store is not current")
check(not sv.is_current({**row, "version": "v0-x"}, "fire", item), "other settings are not current")
check(not sv.is_current(row, "snow-ice", item) or sv.visual_version("snow-ice") == sv.visual_version("fire"),
      "a collection's own settings decide")
no_sr = {"id": item["id"], "assets": {"ortho_visual": item["assets"]["ortho_visual"]}}
check(sv.source_of(no_sr) == ("planet_visual", "https://x/v.tif", "c"), "a scene without SR uses Planet's visual")
check(sv.visual_version("snow-ice") != sv.visual_version("fire"), "the stretch is in the version")
old = {**row, "key": sv.row_key("fire", item["id"]), "id": item["id"], "version": "v0-x", "max": 0.3, "gamma": 1.6,
       "wavelengths": [665.0, 565.0, 490.0], "gsd": 30.0, "width": 10, "height": 10, "size": 1, "sha256": "0"}
probe = json.loads(json.dumps(item))
check(not sv.attach(probe, "fire", {old["key"]: old}) and "visual" not in probe["assets"],
      "a row under older settings is not attached")
check(sv.attach(probe, "fire", {old["key"]: old}, allow_stale=True) and "visual" in probe["assets"],
      "allow_stale attaches a row of the same source under older settings (CI)")
other = {**old, "source": "https://x/b.zarr"}
check(not sv.attach(probe, "fire", {old["key"]: other}, allow_stale=True), "allow_stale never takes another source")

# ---- tools/sync.py restyled(): which collections a settings change makes a run rebuild ----
import sync  # noqa: E402


def restyled_with(rows):
    saved = sync.http_get
    sync.http_get = lambda _url: "".join(json.dumps(r) + "\n" for r in rows).encode()
    try:
        return sync.restyled()
    finally:
        sync.http_get = saved


current = []
for pid, cc in sv.CFG["collections"].items():
    cid = cc.get("id", pid)
    col = json.loads((CAT / cid / "collection.json").read_text())
    for link in (x for x in col["links"] if x["rel"] == "item"):
        iid = link["href"].split("/")[1]
        current.append({"key": sv.row_key(cid, iid), "collection": cid, "id": iid,
                        "version": sv.visual_version(cid), "rendered": "2026-01-01T00:00:00Z"})
gone = {"key": "fire/20200101_000000_00_4001", "collection": "fire", "id": "20200101_000000_00_4001",
        "version": "v0-old", "rendered": "2026-01-01T00:00:00Z"}
check(restyled_with(current + [gone]) == [], "a removed scene's old row restyles nothing")
check(restyled_with([{**r, "version": "v0-old"} if r["collection"] == "fire" else r for r in current]) == ["fire"],
      "an older version restyles its collection")
check(restyled_with([r for r in current if r["collection"] != "urban"]) == ["urban"],
      "a listed scene without a row restyles its collection")
saved_cfg = sync.CFG
sync.CFG = {**saved_cfg, "collections": {**saved_cfg["collections"], "new-theme": {"title": "Not built yet"}}}
try:
    check(restyled_with([{**r, "version": "v0-old"} if r["collection"] == "fire" else r for r in current]) == ["fire"],
          "a configured collection not built yet is skipped, and an old one still restyles")
finally:
    sync.CFG = saved_cfg

# ---- the generated catalog ----
cfg = sv.CFG
n = 0
for pid, cc in cfg["collections"].items():
    cid = cc.get("id", pid)
    col = json.loads((CAT / cid / "collection.json").read_text())
    ov = col["assets"].get("overview")
    want = cc.get("overview_m", cfg["visuals"]["default_overview_m"])
    check(ov is not None and ov.get("gsd") == want and f"{want:g} m" in ov.get("title", ""),
          f"{cid}: the overview asset does not name its {want} m pixel")
    check(ov is not None and {"visual", "overview"} <= set(ov.get("roles", [])), f"{cid}: overview roles")
    check("visual" in col.get("item_assets", {}), f"{cid}: item_assets lacks the items' visual")
    for link in (x for x in col["links"] if x["rel"] == "item"):
        path = CAT / cid / link["href"]
        if not path.exists():
            continue  # test_items.py reports it
        it = json.loads(path.read_text())
        v = it["assets"].get("visual")
        n += 1
        if v is None:
            errors.append(f"{cid}/{it['id']}: no visual asset (run tools/scene_visuals.py)")
            continue
        check(v["href"] == f"./{it['id']}_visual.tif", f"{cid}/{it['id']}: visual href {v['href']}")
        check(v.get("proj:code") == "EPSG:3857", f"{cid}/{it['id']}: visual not in EPSG:3857")
        # Under CI_LIGHT an image may still be one of older settings (--allow-stale-visuals),
        # rendered under another max_side; render() itself refuses an image above the limit.
        if not CI_LIGHT:
            check(max(v["proj:shape"]) <= cfg["visuals"]["max_side"], f"{cid}/{it['id']}: visual above max_side")
        check(set(v["roles"]) == {"visual", "overview"}, f"{cid}/{it['id']}: visual roles {v['roles']}")
        check([b["name"] for b in v["bands"]] == ["red", "green", "blue", "alpha"], f"{cid}/{it['id']}: bands")
        if not CI_LIGHT:
            img = path.parent / v["href"]
            check(img.exists() and img.stat().st_size == v["file:size"],
                  f"{cid}/{it['id']}: {img.name} missing or not {v['file:size']} bytes")

print(f"{n} items checked")
for e in errors[:40]:
    print("FAIL", e)
if errors:
    print(f"{len(errors)} failures")
    raise SystemExit(1)
print("ok")
