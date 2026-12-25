"""Build each collection's derived files: items.parquet, footprints.pmtiles, styles and overview COG.

Run after tools/build_catalog.py. For every collection it writes, under catalog/<id>/:
  * items.parquet        stac-geoparquet mirror of the item JSON, Hilbert-sorted with gpio
  * footprints.parquet   the scene polygons as GeoParquet, the data the PMTiles render
  * footprints.pmtiles   two layers: `footprints` (Planet's scene polygons) and `centres`
                         (one point per scene, so scenes stay visible at world scale)
  * styles/*.json        MapLibre styles over the PMTiles; only categories present in the
                         collection get a legend entry, and a property with one value gets
                         no style
  * overview.tif         RGBA COG mosaic in EPSG:3857 of the scenes' true-colour map images (the
                         item asset `visual`, tools/scene_visuals.py), at the collection's
                         `overview_m` (tools/catalog_config.yaml), newest scene on top
and registers them as collection assets with file:size and file:checksum. An existing
overview.tif is kept unless REBUILD_OVERVIEW=1, because it takes minutes per collection. Run
`tools/build_visuals.py --file-meta-only` after replacing a thumbnail. Run
tools/scene_visuals.py first: every item needs its `visual`.

The PMTiles, parquet and COG files are ignored by git and published with tools/publish.py.
"""
import argparse
import hashlib
import json
import os
import pathlib
import subprocess
import sys
import tempfile

import yaml

ROOT = pathlib.Path(__file__).resolve().parent.parent
CAT = ROOT / "catalog"
CFG = yaml.safe_load((ROOT / "tools" / "catalog_config.yaml").read_text())

# One sequential palette per collection, light to dark, so sibling defaults differ.
PALETTES = [
    ["#fde0c5", "#f59e72", "#e1534c", "#99174d"],
    ["#d4ecd0", "#83c98e", "#2f9b6b", "#0f5a4a"],
    ["#dcd9f4", "#a39be0", "#6c55c4", "#3d1f8a"],
    ["#fff2b3", "#f9c74f", "#e07a1f", "#8a3b00"],
    ["#d2ecf7", "#7cc3e3", "#2b8cbe", "#08457e"],
    ["#f8d3e6", "#e889b8", "#c2378a", "#6e0f4f"],
    ["#e3f0b8", "#a8d063", "#5b9a2c", "#2c5513"],
    ["#f3dcc4", "#d39b67", "#a05a2c", "#5b2b10"],
    ["#d6f0ee", "#7fcdc3", "#2a9d8f", "#14524b"],
]
CATEGORY_COLORS = {
    "quality_category": {"standard": "#2b8cbe", "test": "#e6550d"},
    "collection_mode": {"standard_sensitivity": "#1b9e77", "maximum_sensitivity": "#7570b3", "glint": "#d95f02"},
}
STYLE_TEXT = {
    "month": "Scene footprints, and their centres at small scales, coloured by acquisition month (step legend).",
    "cloud": "Scene footprints coloured by Planet's cloud_percent, in whichever of the bands under 5, 5 to 20 and 20 and over hold scenes.",
    "quality": "Scene footprints coloured by Planet's quality_category (standard or test).",
    "mode": "Scene footprints coloured by Planet's collection_mode (imaging sensitivity mode).",
}
CLOUD_BREAKS = [(5, "#cfe3f3"), (20, "#7ea6cf"), (101, "#35548a")]


def sha(path):
    h = hashlib.sha256(path.read_bytes()).hexdigest()
    return "1220" + h


def run(cmd):
    subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL)


def items_of(d, col):
    return [json.loads((d / link["href"]).read_text()) for link in col["links"] if link["rel"] == "item"]


def items_parquet(d, items):
    import stac_geoparquet.arrow as sga
    with tempfile.TemporaryDirectory() as tmp:
        raw = pathlib.Path(tmp) / "raw.parquet"
        sga.to_parquet(sga.parse_stac_items_to_arrow(items), raw)
        run(["gpio", "sort", "hilbert", "--overwrite", str(raw), str(d / "items.parquet")])


def centre(geom):
    ring = geom["coordinates"][0][:-1]
    return [sum(p[0] for p in ring) / len(ring), sum(p[1] for p in ring) / len(ring)]


def footprint_props(it):
    """The attributes of one scene in footprints.pmtiles and footprints.parquet."""
    p = it["properties"]
    return {"id": it["id"], "date": p["datetime"][:10], "month": int(p["datetime"][:7].replace("-", "")),
            "quality_category": p["quality_category"], "collection_mode": p["collection_mode"],
            "cloud_percent": p["cloud_percent"], "place": p.get("location_description", "")}


def footprints_parquet(d, items):
    """footprints.parquet: the scene polygons footprints.pmtiles draws, one row per scene.

    The GeoParquet the PMTiles render (PORTO-FMT-062), with the same attributes. GeoParquet
    1.1, Hilbert-sorted, with a bbox covering column.
    """
    import duckdb
    with tempfile.TemporaryDirectory() as tmp:
        rows = pathlib.Path(tmp) / "rows.jsonl"
        with rows.open("w") as f:
            for it in sorted(items, key=lambda i: i["id"]):
                f.write(json.dumps({**footprint_props(it), "geom": json.dumps(it["geometry"])}) + "\n")
        raw = pathlib.Path(tmp) / "raw.parquet"
        con = duckdb.connect()
        con.execute("INSTALL spatial; LOAD spatial;")
        con.execute(f"""COPY (SELECT id, CAST(date AS DATE) AS date, CAST(month AS INTEGER) AS month, quality_category,
                                    collection_mode, CAST(cloud_percent AS DOUBLE) AS cloud_percent, place,
                                    ST_GeomFromGeoJSON(geom) AS geometry
                             FROM read_json('{rows}', format='newline_delimited',
                                            columns={{'id': 'VARCHAR', 'date': 'VARCHAR', 'month': 'BIGINT',
                                                      'quality_category': 'VARCHAR', 'collection_mode': 'VARCHAR',
                                                      'cloud_percent': 'DOUBLE', 'place': 'VARCHAR', 'geom': 'VARCHAR'}}))
                        TO '{raw}' (FORMAT parquet)""")
        out = d / "footprints.parquet"
        run(["gpio", "sort", "hilbert", str(raw), str(out), "--overwrite", "--add-bbox",
             "--geoparquet-version", "1.1", "--compression", "zstd"])
        n = con.execute(f"SELECT count(*) FROM read_parquet('{out}')").fetchone()[0]
    if n != len(items):
        raise SystemExit(f"{d.name}: {n} footprints for {len(items)} items")


def footprints(d, items):
    with tempfile.TemporaryDirectory() as tmp:
        poly, pts = pathlib.Path(tmp) / "footprints.geojsonl", pathlib.Path(tmp) / "centres.geojsonl"
        with poly.open("w") as fp, pts.open("w") as fc:
            for it in sorted(items, key=lambda i: i["id"]):
                props = footprint_props(it)
                fp.write(json.dumps({"type": "Feature", "geometry": it["geometry"], "properties": props}) + "\n")
                fc.write(json.dumps({"type": "Feature", "geometry": {"type": "Point", "coordinates": centre(it["geometry"])},
                                     "properties": props}) + "\n")
        run(["tippecanoe", "-q", "-f", "-o", str(d / "footprints.pmtiles"), "-Z0", "-z12", "-r1",
             "--no-feature-limit", "--no-tile-size-limit", "--no-tiny-polygon-reduction",
             "-L", f"footprints:{poly}", "-L", f"centres:{pts}"])


def style(name, title, color_expr, attribution):
    return {
        "version": 8,
        "name": title,
        "metadata": {"description": STYLE_TEXT[name]},
        "sources": {"footprints": {"type": "vector", "url": "pmtiles://../footprints.pmtiles",
                                   "minzoom": 0, "maxzoom": 12,
                                   "attribution": attribution}},
        "layers": [
            {"id": "footprints-fill", "type": "fill", "source": "footprints", "source-layer": "footprints",
             "minzoom": 5, "paint": {"fill-color": color_expr, "fill-opacity": 0.55}},
            {"id": "footprints-line", "type": "line", "source": "footprints", "source-layer": "footprints",
             "minzoom": 5, "paint": {"line-color": "#222222", "line-width": 1}},
            {"id": "centres", "type": "circle", "source": "footprints", "source-layer": "centres",
             "maxzoom": 7, "paint": {"circle-color": color_expr, "circle-radius": 7,
                                     "circle-stroke-color": "#222222", "circle-stroke-width": 1}},
        ],
    }


def month_style(items, palette):
    months = sorted({int(i["properties"]["datetime"][:7].replace("-", "")) for i in items})
    if len(months) < 2:
        return None
    k = min(len(palette), len(months))
    # break points at evenly spaced positions in the sorted list of months present
    breaks = sorted({months[round(j * len(months) / k)] for j in range(1, k)})
    expr = ["step", ["get", "month"], palette[0]]
    for b, c in zip(breaks, palette[1:]):
        expr += [b, c]
    return expr


def build(cid, idx):
    d = CAT / cid
    col = json.loads((d / "collection.json").read_text())
    items = items_of(d, col)
    items_parquet(d, items)
    footprints_parquet(d, items)
    footprints(d, items)
    sdir = d / "styles"
    sdir.mkdir(exist_ok=True)
    for old in sdir.glob("*.json"):
        old.unlink()
    styles = {}
    expr = month_style(items, PALETTES[idx % len(PALETTES)])
    if expr:
        styles["month"] = ("Scenes by acquisition month", expr)
    clouds = [i["properties"]["cloud_percent"] for i in items]
    # One class per break band that holds a scene; no style when only one band does.
    bands = sorted({next(n for n, (top, _c) in enumerate(CLOUD_BREAKS) if c < top) for c in clouds})
    if len(bands) > 1:
        e = ["step", ["get", "cloud_percent"], CLOUD_BREAKS[bands[0]][1]]
        for n in bands[1:]:
            e += [CLOUD_BREAKS[n - 1][0], CLOUD_BREAKS[n][1]]
        styles["cloud"] = ("Scenes by Planet cloud cover (%)", e)
    for prop, title in (("quality_category", "Scenes by Planet quality category"),
                        ("collection_mode", "Scenes by imaging sensitivity mode")):
        present = sorted({i["properties"][prop] for i in items})
        if len(present) > 1:
            e = ["match", ["get", prop]]
            for v in present:
                e += [v, CATEGORY_COLORS[prop][v]]
            e.append("#bbbbbb")
            styles[prop.split("_")[1] if prop == "collection_mode" else "quality"] = (title, e)
    assets = {k: v for k, v in col["assets"].items() if not k.startswith("style-")}
    for n, (key, (title, e)) in enumerate(styles.items()):
        (sdir / f"{key}.json").write_text(json.dumps(style(key, title, e, col["attribution"]), indent=2) + "\n")
        assets[f"style-{key}"] = {"href": f"./styles/{key}.json", "type": "application/vnd.mapbox.style+json",
                                  "roles": ["style", "default"] if n == 0 else ["style"], "title": title,
                                  "description": STYLE_TEXT[key]}
    start = min(i["properties"]["datetime"] for i in items)
    end = max(i["properties"]["datetime"] for i in items)
    lacking = [i["id"] for i in items if "visual" not in i["assets"]]
    if lacking:
        raise SystemExit(f"{cid}: {len(lacking)} items have no visual, e.g. {lacking[0]}: run tools/scene_visuals.py")
    pixel_m = overview_m(cid)
    # The overview must be coarser than most of the images it is made of, so zooming in past it
    # gains detail. An image's Web Mercator pixel is its ground pixel over cos(latitude), so a
    # polar scene's is far coarser than the rest: the median is the measure.
    import math
    import statistics
    median = statistics.median(i["assets"]["visual"]["gsd"] / math.cos(math.radians((i["bbox"][1] + i["bbox"][3]) / 2))
                               for i in items)
    if pixel_m < median:
        raise SystemExit(f"{cid}: overview_m {pixel_m} is finer than its median scene's Web Mercator pixel "
                         f"({median:.1f} m): raise it in tools/catalog_config.yaml")
    # Which images the mosaic was built from, kept outside catalog/ so it is not published.
    stamp = ROOT / "work" / "overview_sources" / f"{cid}.txt"
    # Each line: an image and its file:checksum, then the pixel size, so a re-rendered image
    # or a new pixel size marks the mosaic as stale.
    srcs = "\n".join([*sorted(f"{i['id']} {i['assets']['visual']['file:checksum']}" for i in items),
                      f"pixel {pixel_m}"]) + "\n"
    if not (d / "overview.tif").exists() or os.environ.get("REBUILD_OVERVIEW") == "1":
        overview(d, items, pixel_m)
        stamp.parent.mkdir(parents=True, exist_ok=True)
        stamp.write_text(srcs)
    elif not stamp.exists() or stamp.read_text() != srcs:
        raise SystemExit(f"{cid}: overview.tif was not built from the current scenes; rerun with REBUILD_OVERVIEW=1")
    assets["overview"] = {"href": "./overview.tif", "type": "image/tiff; application=geotiff; profile=cloud-optimized",
                          "roles": ["visual", "overview"],
                          "title": f"Overview mosaic of the scenes' true-colour images at {pixel_m:g} m Web Mercator pixels (EPSG:3857)",
                          "description": (f"Each scene's `visual` asset averaged to {pixel_m:g} m Web Mercator pixels and "
                                          "mosaicked, newest scene on top, as 8-bit RGBA (alpha 0 outside the scenes), "
                                          "for display only. Zoom in past it to the items' own images. Its gsd is "
                                          "the Web Mercator pixel, the ground pixel at the equator."),
                          "gsd": pixel_m,
                          "bands": [{"name": n, "data_type": "uint8"} for n in ("red", "green", "blue", "alpha")],
                          "start_datetime": start, "end_datetime": end}
    col["assets"] = dict(sorted(assets.items()))
    (d / "collection.json").write_text(json.dumps(col, indent=2, ensure_ascii=False) + "\n")
    return len(styles)


def overview_m(cid):
    for pid, cc in CFG["collections"].items():
        if cc.get("id", pid) == cid:
            return cc.get("overview_m", CFG["visuals"]["default_overview_m"])
    raise SystemExit(f"unknown collection {cid}")


def visual_source(d, item):
    """The scene's image: the local file when this machine has it, else its published copy."""
    href = item["assets"]["visual"]["href"]
    local = (d / item["id"] / href).resolve()
    if local.exists():
        if "1220" + hashlib.sha256(local.read_bytes()).hexdigest() != item["assets"]["visual"]["file:checksum"]:
            raise SystemExit(f"{local} does not match its item's file:checksum: run tools/scene_visuals.py")
        return str(local)
    return f"/vsicurl/{CFG['public_base']}/{d.name}/{item['id']}/{href.removeprefix('./')}"


# A sparse COG keeps one offset per tile even where it holds no data: at 512-pixel tiles,
# 450,000 pixels a side is at most about 770,000 tiles, a few MB of offsets read in part.
MAX_SIDE = 450_000


def embed_vrt_statistics(rgba_vrt, mosaic):
    """Write the exact statistics of the mosaic into each band of the RGBA VRT."""
    import re
    import rasterio
    from rasterio.windows import Window
    from scene_visuals import rgba_statistics
    with rasterio.open(mosaic) as src:
        tags = rgba_statistics(lambda b, r, c, h, w: src.read(b, window=Window(c, r, w, h)), src.height, src.width)
    text = rgba_vrt.read_text()
    bands = re.findall(r"<VRTRasterBand [^>]*>", text)
    if len(bands) != 4:
        raise SystemExit(f"{rgba_vrt}: expected 4 bands, found {len(bands)}")
    for tag, t in zip(bands, tags):
        md = "<Metadata>" + "".join(f'<MDI key="{k}">{v}</MDI>' for k, v in t.items()) + "</Metadata>"
        text = text.replace(tag, tag + md, 1)
    rgba_vrt.write_text(text)


def overview(d, items, pixel_m):
    from concurrent.futures import ThreadPoolExecutor
    # Oldest first: gdalbuildvrt draws later files over earlier ones, so the newest is on top.
    scenes = sorted(items, key=lambda i: (i["properties"]["datetime"], i["id"]))
    env = {**os.environ, "GDAL_DISABLE_READDIR_ON_OPEN": "EMPTY_DIR", "CPL_VSIL_CURL_ALLOWED_EXTENSIONS": ".tif",
           "GDAL_HTTP_MAX_RETRY": "5", "GDAL_HTTP_RETRY_DELAY": "2"}
    # Big intermediate files: put them on the conversion scratch disk when there is one.
    scratch = os.environ.get("TANAGER_SCRATCH")
    if scratch:
        pathlib.Path(scratch).mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=scratch) as tmp:
        parts = [pathlib.Path(tmp) / f"{n:05d}.tif" for n in range(len(scenes))]

        def warp(pair):
            it, out = pair
            # On the collection's grid (-tap), averaging; GDAL reads the image's internal
            # overview nearest the target pixel.
            subprocess.run(["gdalwarp", "-q", "-overwrite", "-t_srs", "EPSG:3857", "-tr", str(pixel_m), str(pixel_m),
                            "-tap", "-r", "average", "-srcalpha", "-dstalpha", "-ot", "Byte",
                            "-co", "COMPRESS=DEFLATE", "-co", "TILED=YES", visual_source(d, it), str(out)],
                           check=True, env=env)
        with ThreadPoolExecutor(max_workers=8) as pool:
            list(pool.map(warp, zip(scenes, parts)))
        vrt = pathlib.Path(tmp) / "mosaic.vrt"
        subprocess.run(["gdalbuildvrt", "-q", str(vrt), *map(str, parts)], check=True, env=env)
        info = json.loads(subprocess.run(["gdalinfo", "-json", str(vrt)], capture_output=True, text=True,
                                         check=True, env=env).stdout)
        # gdalbuildvrt skips a file it cannot mosaic with only a warning: "files" lists the
        # VRT and then every source it kept.
        if set(info["files"][1:]) != set(map(str, parts)):
            raise SystemExit(f"{d.name}: the mosaic holds {len(info['files']) - 1} of {len(parts)} scenes")
        w, h = info["size"]
        if max(w, h) > MAX_SIDE:
            raise SystemExit(f"{d.name}: the mosaic is {w} x {h} pixels; raise its overview_m")
        # Exact statistics, embedded in an RGBA VRT that the COG is copied from (GDAL's own
        # statistics of an alpha-masked mosaic are wrong; PTL-DAT-009 and PTL-DAT-010 need them).
        rgba = pathlib.Path(tmp) / "rgba.vrt"
        subprocess.run(["gdal_translate", "-q", "-of", "VRT", "-b", "1", "-b", "2", "-b", "3", "-b", "4",
                        "-colorinterp", "red,green,blue,alpha", str(vrt), str(rgba)], check=True, env=env)
        embed_vrt_statistics(rgba, vrt)
        tmp_out = d / "overview.tif.tmp"
        subprocess.run(["gdal_translate", "-q", "-of", "COG", "-co", "COMPRESS=DEFLATE", "-co", "PREDICTOR=2",
                        "-co", "SPARSE_OK=TRUE", "-co", "BLOCKSIZE=512", "-co", "RESAMPLING=AVERAGE",
                        "-co", "OVERVIEWS=IGNORE_EXISTING", str(rgba), str(tmp_out)], check=True, env=env)
        os.replace(tmp_out, d / "overview.tif")
    print(f"{d.name}: overview of {len(scenes)} scenes at {pixel_m} m, {w} x {h} px, "
          f"{(d / 'overview.tif').stat().st_size / 1e6:.1f} MB", flush=True)


def file_meta(cid):
    d = CAT / cid
    col = json.loads((d / "collection.json").read_text())
    for a in col["assets"].values():
        if "://" in a["href"]:
            continue
        p = d / a["href"]
        if p.exists():
            a["file:size"] = p.stat().st_size
            a["file:checksum"] = sha(p)
    (d / "collection.json").write_text(json.dumps(col, indent=2, ensure_ascii=False) + "\n")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", action="append")
    ap.add_argument("--file-meta-only", action="store_true")
    a = ap.parse_args()
    for idx, (pid, cc) in enumerate(CFG["collections"].items()):
        cid = cc.get("id", pid)
        if a.only and cid not in a.only:
            continue
        if not a.file_meta_only:
            n = build(cid, idx)
            print(f"{cid}: {n} styles", flush=True)
        file_meta(cid)
    return 0


if __name__ == "__main__":
    sys.exit(main())
