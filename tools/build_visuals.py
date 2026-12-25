"""Build each collection's derived files: items.parquet, footprints.pmtiles, styles and overview COG.

Run after tools/build_catalog.py. For every collection it writes, under catalog/<id>/:
  * items.parquet        stac-geoparquet mirror of the item JSON, Hilbert-sorted with gpio
  * footprints.parquet   the scene polygons as GeoParquet, the data the PMTiles render
  * footprints.pmtiles   two layers: `footprints` (Planet's scene polygons) and `centres`
                         (one point per scene, so scenes stay visible at world scale)
  * styles/*.json        MapLibre styles over the PMTiles; only categories present in the
                         collection get a legend entry, and a property with one value gets
                         no style
  * overview.tif         COG mosaic of the scenes' ortho_visual COGs in EPSG:3857 at 240 m
and registers them as collection assets with file:size and file:checksum. An existing
overview.tif is kept unless REBUILD_OVERVIEW=1, because it takes minutes per collection. Run
`tools/build_visuals.py --file-meta-only` after replacing a thumbnail.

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
    # Which visual COGs the mosaic was built from, kept outside catalog/ so it is not published.
    stamp = ROOT / "work" / "overview_sources" / f"{cid}.txt"
    # Each line: the COG's URL and its file:checksum, so a file Planet replaced behind the
    # same URL also marks the mosaic as stale.
    srcs = "\n".join(sorted(f"{v['href']} {v.get('file:checksum', '')}"
                             for v in (i["assets"]["ortho_visual"] for i in items))) + "\n"
    if not (d / "overview.tif").exists() or os.environ.get("REBUILD_OVERVIEW") == "1":
        overview(d, items)
        stamp.parent.mkdir(parents=True, exist_ok=True)
        stamp.write_text(srcs)
    elif not stamp.exists() or stamp.read_text() != srcs:
        raise SystemExit(f"{cid}: overview.tif was not built from the current scenes; rerun with REBUILD_OVERVIEW=1")
    assets["overview"] = {"href": "./overview.tif", "type": "image/tiff; application=geotiff; profile=cloud-optimized",
                          "roles": ["visual", "overview"],
                          "title": "Overview mosaic of the scenes' visual RGB at 240 m (EPSG:3857)",
                          "description": "Planet's ortho_visual COGs resampled to 240 m in Web Mercator, for display only.",
                          "start_datetime": start, "end_datetime": end}
    col["assets"] = dict(sorted(assets.items()))
    (d / "collection.json").write_text(json.dumps(col, indent=2, ensure_ascii=False) + "\n")
    return len(styles)


def cog_versions(hrefs):
    """The ETag of each visual COG now."""
    from upstream import sweep
    return {h: v["etag"] for h, v in sweep(hrefs).items()}


def overview(d, items):
    hrefs = [i["assets"]["ortho_visual"]["href"] for i in sorted(items, key=lambda i: i["id"])]
    srcs = ["/vsicurl/" + h for h in hrefs]
    # The mosaic must be of the versions the items' checksums describe: those of the sync's
    # sweep (work/upstream_heads.json) when there is one, and unchanged while GDAL reads them.
    from upstream import load_heads
    saved = load_heads()
    before = cog_versions(hrefs)
    moved = [h for h in hrefs if h in saved and saved[h]["etag"] != before[h]]
    if moved:
        raise SystemExit(f"{len(moved)} visual COGs changed since they were hashed, e.g. {moved[0]}: sync again")
    # Big intermediate file: put it on the conversion scratch disk when there is one.
    scratch = os.environ.get("TANAGER_SCRATCH")
    if scratch:
        pathlib.Path(scratch).mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=scratch) as tmp:
        lst = pathlib.Path(tmp) / "srcs.txt"
        lst.write_text("\n".join(srcs) + "\n")
        vrt = pathlib.Path(tmp) / "warp.tif"
        env = {"GDAL_DISABLE_READDIR_ON_OPEN": "EMPTY_DIR", "CPL_VSIL_CURL_ALLOWED_EXTENSIONS": ".tif",
               "GDAL_HTTP_MAX_RETRY": "5", "PATH": "/usr/bin:/bin"}
        subprocess.run(["gdalwarp", "-q", "-overwrite", "-t_srs", "EPSG:3857", "-tr", "240", "240", "-tap",
                        "-r", "average", "-srcalpha", "-dstalpha", "-wo", "NUM_THREADS=8", "-multi",
                        "-co", "TILED=YES", "-co", "SPARSE_OK=TRUE", "-co", "COMPRESS=DEFLATE",
                        "--optfile", str(lst), str(vrt)], check=True, env=env)
        subprocess.run(["gdal_translate", "-q", "-of", "COG", "-co", "COMPRESS=DEFLATE", "-co", "SPARSE_OK=TRUE",
                        "-co", "OVERVIEW_COMPRESS=DEFLATE", "-co", "BLOCKSIZE=512", str(vrt), str(d / "overview.tif")],
                       check=True, env=env)
    if cog_versions(hrefs) != before:
        (d / "overview.tif").unlink()
        raise SystemExit(f"{d.name}: a visual COG changed while the overview was built: rebuild it")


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
