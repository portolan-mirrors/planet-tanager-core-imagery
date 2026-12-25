"""Render one true-colour map image (the item asset `visual`) per scene, and keep their table.

    python tools/scene_visuals.py                  # render what is new or changed, all collections
    python tools/scene_visuals.py --only fire      # one collection
    python tools/scene_visuals.py --publish-table  # after tools/publish.py: publish the table

Planet's own visual COG (`ortho_visual`) is in the scene's UTM zone, and the PlanetScope mosaic
some items carry (`recent_monthly_mosaic`) is not Tanager imagery. So each item gets, from this
mirror, an image a web map draws as it is:

- the surface reflectance at the bands nearest 665, 565 and 490 nm as red, green and blue, the
  wavelengths Planet's Tanager Product Specification (November 2025, Table 3-D) gives for its
  ortho visual product, read from the scene's `ortho_sr_zarr` store (the overview level nearest
  the target pixel, never a coarser one);
- warped from UTM to Web Mercator (EPSG:3857), averaging reflectance;
- stretched on the collection's fixed reflectance range (`visual_max` in
  tools/catalog_config.yaml: 0 to that value, then a display gamma), the same for every scene of
  a collection, so neighbouring scenes meet without a brightness step;
- written as an 8-bit RGBA COG, alpha 0 where any of the three bands has no value, at most
  `max_side` pixels a side, with internal overviews.

A scene without surface reflectance (Planet published none for a few) gets Planet's own
`ortho_visual` COG warped to Web Mercator instead, with Planet's colours.

The image is catalog/<collection>/<scene>/<scene>_visual.tif, published by tools/publish.py with
the item. work/visuals.jsonl has one row per image: what it was rendered from (the store's href,
which changes with every conversion, or Planet's COG href and checksum), the render settings'
version, and the image's size and sha256. A row is current while both match, so a sync renders
only new or replaced scenes and changed settings. tools/build_catalog.py attaches the asset of
every current row. The table is published at data/visuals.jsonl, after the images, and
`tools/sync.py fetch` starts from that copy, so a fresh runner renders only what it must.
"""
import argparse
import datetime as dt
import hashlib
import json
import math
import os
import pathlib
import subprocess
import sys
import tempfile
import urllib.error
import urllib.request

import yaml

ROOT = pathlib.Path(__file__).resolve().parent.parent
CAT = ROOT / "catalog"
TABLE = ROOT / "work" / "visuals.jsonl"
CFG = yaml.safe_load((ROOT / "tools" / "catalog_config.yaml").read_text())
VIS = CFG["visuals"]
PUB = CFG["public_base"]
COG_TYPE = "image/tiff; application=geotiff; profile=cloud-optimized"
BANDS = ("red", "green", "blue")
GDAL_ENV = {"GDAL_DISABLE_READDIR_ON_OPEN": "EMPTY_DIR", "CPL_VSIL_CURL_ALLOWED_EXTENSIONS": ".tif",
            "GDAL_HTTP_MAX_RETRY": "5", "GDAL_HTTP_RETRY_DELAY": "2"}


def collection_cfg(cid):
    for pid, cc in CFG["collections"].items():
        if cc.get("id", pid) == cid:
            return cc
    raise SystemExit(f"unknown collection {cid}")


def visual_max(cid):
    return float(collection_cfg(cid).get("visual_max", VIS["default_max"]))


def settings(cid):
    """Everything an image of this collection depends on besides its source."""
    return {"method": VIS["version"], "wavelengths": [VIS["wavelengths"][b] for b in BANDS],
            "max": visual_max(cid), "gamma": VIS["gamma"], "max_side": VIS["max_side"]}


def visual_version(cid):
    s = json.dumps(settings(cid), sort_keys=True)
    return f"v{VIS['version']}-{hashlib.sha256(s.encode()).hexdigest()[:10]}"


def source_of(item):
    """(method, href, checksum) of the asset a scene's image is rendered from."""
    a = item["assets"]
    if "ortho_sr_zarr" in a:
        return "sr", a["ortho_sr_zarr"]["href"], a["ortho_sr_zarr"].get("file:checksum", "")
    if "ortho_visual" in a:
        return "planet_visual", a["ortho_visual"]["href"], a["ortho_visual"].get("file:checksum", "")
    return None


def row_key(cid, iid):
    return f"{cid}/{iid}"


def image_path(cid, iid):
    return CAT / cid / iid / f"{iid}_visual.tif"


def is_current(row, cid, item):
    src = source_of(item)
    return bool(row) and src is not None and row["method"] == src[0] and row["source"] == src[1] \
        and row["source_checksum"] == src[2] and row["version"] == visual_version(cid)


def read_table(path=TABLE):
    """{key: the latest row} of a table file; empty when there is none."""
    return parse_table(path.read_text()) if path.exists() else {}


def parse_table(text):
    """{key: the latest row} of a table's JSON lines."""
    out = {}
    for line in text.splitlines():
        if line.strip():
            r = json.loads(line)
            if r["key"] not in out or r["rendered"] >= out[r["key"]]["rendered"]:
                out[r["key"]] = r
    return out


def write_table(rows, path=TABLE):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text("".join(json.dumps(r, sort_keys=True) + "\n" for r in sorted(rows.values(), key=lambda r: r["key"])))
    tmp.replace(path)


def visual_asset(row):
    """The item asset of a table row."""
    lo_hi = f"0 to {row['max']:g}"
    if row["method"] == "sr":
        how = ("Derived by this mirror for display, not for measurement: the surface reflectance of the "
               f"bands nearest {', '.join(f'{w:.1f}' for w in row['wavelengths'])} nm (Planet's red, green and "
               "blue for its visual product) from the `ortho_sr_zarr` store, warped to Web Mercator averaging "
               f"reflectance, stretched linearly over {lo_hi} reflectance (this collection's range, the same for "
               f"every scene) with a display gamma of {row['gamma']:g}, as 8-bit RGBA, alpha 0 where a band has "
               "no value.")
    else:
        how = ("Planet published no surface reflectance for this scene, so this is Planet's own `ortho_visual` "
               "COG warped by this mirror to Web Mercator as 8-bit RGBA, with Planet's colours.")
    return {
        "href": f"./{row['id']}_visual.tif",
        "type": COG_TYPE,
        "title": "True-colour map image (Web Mercator)",
        "description": how,
        "roles": ["visual", "overview"],
        "gsd": row["gsd"],
        "proj:code": "EPSG:3857",
        "proj:shape": [row["height"], row["width"]],
        "bands": [{"name": n, "data_type": "uint8"} for n in (*BANDS, "alpha")],
        "file:size": row["size"],
        "file:checksum": "1220" + row["sha256"],
    }


def attach(item, cid, table, allow_stale=False):
    """Add the `visual` asset of a current row to an item, in place. True when it did.
    allow_stale also takes a row of the item's current source under older settings: CI checks
    a change of settings against the images still published, before they are re-rendered."""
    row = table.get(row_key(cid, item["id"]))
    src = source_of(item)
    stale_ok = allow_stale and bool(row) and src is not None and (row["method"], row["source"],
                                                                   row["source_checksum"]) == src
    if not (is_current(row, cid, item) or stale_ok):
        item["assets"].pop("visual", None)
        return False
    item["assets"]["visual"] = visual_asset(row)
    item["assets"] = dict(sorted(item["assets"].items()))
    return True


# ---- rendering (needs GDAL on PATH, rasterio, numpy, xarray and zarr) ----

def run(cmd):
    env = {**os.environ, **GDAL_ENV}
    p = subprocess.run(cmd, env=env, capture_output=True, text=True)
    if p.returncode != 0:
        raise RuntimeError(f"{cmd[0]} failed: {p.stderr.strip()[-800:]}")


def mercator_side(bbox):
    """The longer side, in Web Mercator metres, of a lon/lat bbox."""
    w, s, e, n = bbox[:4] if len(bbox) == 4 else (bbox[0], bbox[1], bbox[3], bbox[4])
    if e < w:
        e += 360

    def y(lat):
        lat = max(min(lat, 85.0511), -85.0511)
        return math.log(math.tan(math.pi / 4 + math.radians(lat) / 2)) * 6378137.0
    return max(math.radians(e - w) * 6378137.0, y(n) - y(s))


def pick_level(layout, ground_m):
    """The coarsest level of the store's multiscales layout whose pixel is no coarser than
    ground_m, so every output pixel averages one or more stored pixels."""
    best = layout[0]
    for lv in layout:
        if lv["spatial:transform"][0] <= ground_m * 1.0001:
            best = lv
    return best


def read_sr(href, bbox, max_side):
    """The three bands' reflectance (float32, NaN where any is missing) at the level that fits,
    with its transform, CRS and the wavelengths read."""
    import numpy as np
    import xarray as xr
    import zarr
    root = zarr.open_group(href, mode="r")
    layout = root.attrs["multiscales"]["layout"]
    crs = root.attrs["proj:code"]
    lat = (bbox[1] + bbox[-1]) / 2
    native = layout[0]["spatial:transform"][0]
    pixel_m = max(native / math.cos(math.radians(lat)), mercator_side(bbox) / max_side)
    lv = pick_level(layout, pixel_m * math.cos(math.radians(lat)))
    group = lv["asset"].rpartition("/")[0] or None
    ds = xr.open_zarr(href, group=group, chunks={}) if group else xr.open_zarr(href, chunks={})
    want = [VIS["wavelengths"][b] for b in BANDS]
    cube = ds.surface_reflectance.sel(wavelength=want, method="nearest")
    got = [float(w) for w in cube.wavelength.values]
    if any(abs(g - w) > 10 for g, w in zip(got, want)):
        raise RuntimeError(f"{href}: the nearest bands are {got} nm, not near {want}")
    data = cube.values.astype(np.float32)
    data[:, ~np.isfinite(data).all(axis=0)] = np.nan
    return data, lv["spatial:transform"], crs, got, pixel_m


def to_bytes(sr, vmax, gamma):
    """Reflectance 0..vmax to 1..255 with a display gamma; 0 is left for no value."""
    import numpy as np
    x = np.clip(np.nan_to_num(sr, nan=0.0) / vmax, 0, 1) ** (1 / gamma)
    return (1 + np.round(x * 254)).astype(np.uint8)


def stats_tags(n, total, squares, lo, hi, valid_percent):
    """GDAL STATISTICS_* tags from running sums."""
    mean = float(total) / n
    std = max(float(squares) / n - mean * mean, 0.0) ** 0.5
    return {"STATISTICS_MINIMUM": f"{float(lo):g}", "STATISTICS_MAXIMUM": f"{float(hi):g}",
            "STATISTICS_MEAN": repr(mean), "STATISTICS_STDDEV": repr(std),
            "STATISTICS_VALID_PERCENT": f"{valid_percent:.6g}"}


def rgba_statistics(read_block, height, width, step=4096):
    """Exact statistics of an RGBA raster: of each colour band over the pixels alpha marks
    valid, and of alpha over every pixel. read_block(band, row, col, h, w) returns a block.
    GDAL's own statistics of an alpha-masked raster are not these, so they are computed here
    and embedded (PTL-DAT-009, PTL-DAT-010)."""
    import numpy as np
    acc = [[0, 0.0, 0.0, 255.0, 0.0] for _ in range(3)]
    a_sum = a_sq = 0.0
    for row in range(0, height, step):
        for col in range(0, width, step):
            h, w = min(step, height - row), min(step, width - col)
            a = read_block(4, row, col, h, w)
            af = a.astype(np.float64)
            a_sum += af.sum()
            a_sq += (af * af).sum()
            if not a.any():
                continue
            for b in range(3):
                v = read_block(b + 1, row, col, h, w)[a > 0].astype(np.float64)
                acc[b][0] += v.size
                acc[b][1] += v.sum()
                acc[b][2] += (v * v).sum()
                acc[b][3] = min(acc[b][3], v.min())
                acc[b][4] = max(acc[b][4], v.max())
    pixels = height * width
    if not acc[0][0]:
        raise RuntimeError("the raster holds no valid pixel")
    out = [stats_tags(n, t, q, lo, hi, 100 * n / pixels) for n, t, q, lo, hi in acc]
    out.append(stats_tags(pixels, a_sum, a_sq, 0.0, 255.0, 100.0))
    return out


def embed_statistics(tif):
    """Write exact statistics into each band of an RGBA GeoTIFF, in place."""
    import rasterio
    from rasterio.windows import Window
    with rasterio.open(tif, "r+") as ds:
        tags = rgba_statistics(lambda b, r, c, h, w: ds.read(b, window=Window(c, r, w, h)), ds.height, ds.width)
        for b, t in enumerate(tags, start=1):
            ds.update_tags(b, **t)


def write_cog(rgba_tif, out):
    embed_statistics(rgba_tif)
    tmp_out = out.with_suffix(".tif.tmp")
    run(["gdal_translate", "-q", "-of", "COG", "-co", "COMPRESS=DEFLATE", "-co", "PREDICTOR=2",
         "-co", "BLOCKSIZE=512", "-co", "RESAMPLING=AVERAGE", "-co", "OVERVIEWS=IGNORE_EXISTING",
         "-colorinterp", "red,green,blue,alpha", str(rgba_tif), str(tmp_out)])
    os.replace(tmp_out, out)


def render_sr(href, bbox, cid, out):
    import numpy as np
    import rasterio
    from rasterio.transform import Affine
    from rasterio.warp import transform_bounds
    max_side = VIS["max_side"]
    data, tr, crs, got, pixel_m = read_sr(href, bbox, max_side)
    with tempfile.TemporaryDirectory() as tmp:
        t = pathlib.Path(tmp)
        utm = t / "utm.tif"
        with rasterio.open(utm, "w", driver="GTiff", width=data.shape[2], height=data.shape[1], count=3,
                           dtype="float32", nodata=float("nan"), crs=crs, transform=Affine(*tr),
                           compress="deflate") as dst:
            dst.write(data)
        with rasterio.open(utm) as src:
            x0, y0, x1, y1 = transform_bounds(src.crs, "EPSG:3857", *src.bounds, densify_pts=21)
        # The warped grid can reach past the item's bbox: size the pixel on it too.
        pixel_m = max(pixel_m, max(x1 - x0, y1 - y0) / max_side * 1.0001)
        merc = t / "merc.tif"
        run(["gdalwarp", "-q", "-overwrite", "-t_srs", "EPSG:3857", "-tr", repr(pixel_m), repr(pixel_m),
             "-r", "average", "-srcnodata", "nan", "-dstnodata", "nan", "-wo", "INIT_DEST=NO_DATA",
             "-co", "COMPRESS=DEFLATE", str(utm), str(merc)])
        with rasterio.open(merc) as m:
            sr = m.read()
            profile = m.profile
        valid = np.isfinite(sr).all(axis=0)
        if not valid.any():
            raise RuntimeError(f"{href}: the warped scene holds no valid pixel")
        rgb = to_bytes(sr, visual_max(cid), VIS["gamma"])
        rgb[:, ~valid] = 0
        alpha = np.where(valid, 255, 0).astype(np.uint8)
        profile.update(driver="GTiff", dtype="uint8", count=4, nodata=None, photometric="RGB", compress="deflate")
        profile.pop("blockxsize", None)
        profile.pop("blockysize", None)
        rgba = t / "rgba.tif"
        with rasterio.open(rgba, "w", **profile) as dst:
            dst.write(rgb[0], 1)
            dst.write(rgb[1], 2)
            dst.write(rgb[2], 3)
            dst.write(alpha, 4)
        write_cog(rgba, out)
    return pixel_m, got


def render_planet_visual(href, bbox, out):
    import rasterio
    from rasterio.warp import transform_bounds
    max_side = VIS["max_side"]
    src_url = "/vsicurl/" + href
    with rasterio.Env(**GDAL_ENV), rasterio.open(src_url) as src:
        native = src.res[0]
        x0, y0, x1, y1 = transform_bounds(src.crs, "EPSG:3857", *src.bounds, densify_pts=21)
    lat = (bbox[1] + bbox[-1]) / 2
    pixel_m = max(native / math.cos(math.radians(lat)), max(x1 - x0, y1 - y0) / max_side * 1.0001)
    with tempfile.TemporaryDirectory() as tmp:
        rgba = pathlib.Path(tmp) / "rgba.tif"
        run(["gdalwarp", "-q", "-overwrite", "-t_srs", "EPSG:3857", "-tr", repr(pixel_m), repr(pixel_m),
             "-r", "average", "-srcalpha", "-dstalpha", "-co", "COMPRESS=DEFLATE", "-co", "ALPHA=YES",
             src_url, str(rgba)])
        write_cog(rgba, out)
    return pixel_m, None


def render(cid, item):
    import rasterio
    method, href, checksum = source_of(item)
    out = image_path(cid, item["id"])
    out.parent.mkdir(parents=True, exist_ok=True)
    if method == "sr":
        pixel_m, got = render_sr(href, item["bbox"], cid, out)
    else:
        pixel_m, got = render_planet_visual(href, item["bbox"], out)
    with rasterio.open(out) as r:
        w, h = r.width, r.height
        if r.count != 4 or not r.overviews(1) and max(w, h) > 512:
            raise RuntimeError(f"{out}: expected 4 bands with internal overviews")
        if any("STATISTICS_VALID_PERCENT" not in r.tags(b) for b in range(1, 5)):
            raise RuntimeError(f"{out}: the COG lost its band statistics")
    if max(w, h) > VIS["max_side"]:
        raise RuntimeError(f"{out}: rendered {w} x {h}, above {VIS['max_side']} a side")
    data = out.read_bytes()
    lat = (item["bbox"][1] + item["bbox"][-1]) / 2
    s = settings(cid)
    return {"key": row_key(cid, item["id"]), "collection": cid, "id": item["id"], "method": method,
            "source": href, "source_checksum": checksum, "version": visual_version(cid),
            "wavelengths": got or s["wavelengths"], "max": s["max"], "gamma": s["gamma"],
            "width": w, "height": h, "pixel_m": round(pixel_m, 3),
            "gsd": round(pixel_m * math.cos(math.radians(lat)), 2),
            "size": len(data), "sha256": hashlib.sha256(data).hexdigest(),
            "rendered": dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")}


def items_of(cid):
    col = json.loads((CAT / cid / "collection.json").read_text())
    return [json.loads((CAT / cid / link["href"]).read_text()) for link in col["links"] if link["rel"] == "item"]


def fetch_image(row):
    """Make a current row's image present here: True when the local file has the row's
    sha256, or its published copy (downloaded, then checked) does. False when it is published
    nowhere, or not with these bytes, so it must be rendered again."""
    local = image_path(row["collection"], row["id"])
    if local.exists() and hashlib.sha256(local.read_bytes()).hexdigest() == row["sha256"]:
        return True
    url = f"{PUB}/{row['collection']}/{row['id']}/{row['id']}_visual.tif"
    for attempt in range(3):
        try:
            with urllib.request.urlopen(url, timeout=120) as r:
                data = r.read()
            break
        except urllib.error.HTTPError as exc:
            if exc.code in (403, 404):
                return False
            if attempt == 2:
                raise
        except urllib.error.URLError:
            if attempt == 2:
                raise
    if hashlib.sha256(data).hexdigest() != row["sha256"]:
        return False
    local.parent.mkdir(parents=True, exist_ok=True)
    tmp = local.with_suffix(".tif.tmp")
    tmp.write_bytes(data)
    os.replace(tmp, local)
    return True


def stale_collections():
    """The collections with an item whose image is not current."""
    table = read_table()
    out = []
    for pid, cc in CFG["collections"].items():
        cid = cc.get("id", pid)
        if any(not is_current(table.get(row_key(cid, it["id"])), cid, it) for it in items_of(cid)):
            out.append(cid)
    return out


def set_item_assets(cid, items):
    """Keep collection.json's item_assets in step with the `visual` the items now carry."""
    path = CAT / cid / "collection.json"
    col = json.loads(path.read_text())
    ia = col.get("item_assets", {})
    if any("visual" in it["assets"] for it in items):
        v = next(it["assets"]["visual"] for it in items if "visual" in it["assets"])
        ia["visual"] = {k: v[k] for k in ("type", "roles", "title")}
    else:
        ia.pop("visual", None)
    col["item_assets"] = dict(sorted(ia.items()))
    text = json.dumps(col, indent=2, ensure_ascii=False) + "\n"
    if path.read_text() != text:
        path.write_text(text)


def cmd_render(a):
    from concurrent.futures import ThreadPoolExecutor
    import importlib
    # Imported once here: a first import of dask from several threads at once races.
    importlib.import_module("dask.array")
    table = read_table()
    cids = [cc.get("id", pid) for pid, cc in CFG["collections"].items()]
    todo, kept = [], 0
    for cid in cids:
        if a.only and cid not in a.only:
            continue
        for it in items_of(cid):
            if source_of(it) is None:
                raise SystemExit(f"{cid}/{it['id']}: no ortho_sr_zarr and no ortho_visual to render")
            row = table.get(row_key(cid, it["id"]))
            if is_current(row, cid, it) and not a.force:
                kept += 1
                continue
            todo.append((cid, it))
    # A current row is reused only while its image is here or published with its bytes; a
    # published one is downloaded, so the overviews, thumbnails and local gates can read it.
    with ThreadPoolExecutor(max_workers=16) as pool:
        rows = [table[row_key(c, i["id"])] for c in cids if not a.only or c in a.only
                for i in items_of(c) if is_current(table.get(row_key(c, i["id"])), c, i)]
        lost = [r for r, ok in zip(rows, pool.map(fetch_image, rows)) if not ok]
    if not a.force:
        for r in lost:
            todo.append((r["collection"], json.loads((CAT / r["collection"] / r["id"] / f"{r['id']}.json").read_text())))
    print(f"{kept - len(lost)} images current; {len(todo)} to render ({len(lost)} lost)", flush=True)
    failed = []

    def work(pair):
        cid, it = pair
        try:
            return render(cid, it)
        except Exception as exc:  # noqa: BLE001 - reported below; the run fails
            failed.append(f"{cid}/{it['id']}: {str(exc)[:300]}")
            return None
    with ThreadPoolExecutor(max_workers=a.workers) as pool:
        new = [r for r in pool.map(work, todo) if r is not None]
    for r in new:
        table[r["key"]] = r
    if new:
        write_table(table)
    print(f"{len(new)} rendered ({sum(r['size'] for r in new) / 1e6:.1f} MB)", flush=True)
    # Attach the assets now, so the items written before this run carry them.
    for cid in cids:
        if a.only and cid not in a.only:
            continue
        items = items_of(cid)
        for it in items:
            if attach(it, cid, table):
                (CAT / cid / it["id"] / f"{it['id']}.json").write_text(json.dumps(it, indent=1, ensure_ascii=False) + "\n")
        set_item_assets(cid, items)
    for msg in failed:
        print(f"FAILED {msg}", file=sys.stderr)
    return 1 if failed else 0


def cmd_publish_table(_a):
    """Merge work/visuals.jsonl into data/visuals.jsonl at the destination. Every row the
    destination does not list yet, or lists at another size, must have its image there."""
    from publish import aws_session, load_config, s3_client, split_s3_uri
    from upload_zarr import put_merged
    cfg = load_config()
    bucket, prefix = split_s3_uri(cfg["write_prefix"])
    c = s3_client(aws_session(cfg), cfg)
    mine = list(read_table().values())
    ours = {(r["key"], r["sha256"]) for r in mine}
    if not mine:
        raise SystemExit("work/visuals.jsonl is empty: not publishing it")
    key = f"{prefix}/data/visuals.jsonl".lstrip("/")

    def check(rows, _listed):
        # The destination's own rows were checked when they were written.
        for r in (r for r in rows if (r["key"], r["sha256"]) in ours):
            k = f"{prefix}/{r['collection']}/{r['id']}/{r['id']}_visual.tif".lstrip("/")
            try:
                size = c.head_object(Bucket=bucket, Key=k)["ContentLength"]
            except Exception as exc:  # noqa: BLE001 - a 404 ClientError, by endpoint
                raise SystemExit(f"{k} is not at the destination ({exc}): publish the catalog first")
            if size != r["size"]:
                raise SystemExit(f"{k} is {size} bytes at the destination, the table says {r['size']}")
    put_merged(c, bucket, key, mine, "key", check)
    print(f"published data/visuals.jsonl ({len(mine)} local rows)")
    return 0


def main():
    sys.path.insert(0, str(ROOT / "tools"))
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--only", action="append", help="only this collection (repeatable)")
    ap.add_argument("--workers", type=int, default=8)
    ap.add_argument("--force", action="store_true", help="render every image again")
    ap.add_argument("--publish-table", action="store_true")
    ap.add_argument("--stale", action="store_true", help="print the collections with an image to render, one a line")
    a = ap.parse_args()
    if a.stale:
        print("\n".join(stale_collections()))
        return 0
    return cmd_publish_table(a) if a.publish_table else cmd_render(a)


if __name__ == "__main__":
    sys.exit(main())
