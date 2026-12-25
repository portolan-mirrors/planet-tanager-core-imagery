"""Generate the STAC items and collections of this catalog from Planet's STAC and the Zarr manifest.

Inputs
  * work/source/            Planet's STAC, crawled by tools/crawl_source.py
  * work/zarr_manifest.jsonl one line per converted store, written by tools/convert_all.py
                            (published at <public_base>/data/zarr_manifest.jsonl; pass
                            --manifest-url to read it from there, as CI does)
  * work/visuals.jsonl      one line per rendered scene image, written by
                            tools/scene_visuals.py (published at data/visuals.jsonl; pass
                            --visuals-url to read it from there). An item gets its `visual`
                            asset only from a row rendered from its current store.
  * tools/catalog_config.yaml
Outputs (all under catalog/)
  * <collection>/collection.json, committed
  * <collection>/<item>/<item>.json, generated and ignored by git
The root catalog.json, READMEs and AGENTS.md files are written by tools/build_docs.py.

The build is deterministic: the same inputs give byte-identical output.
"""
import argparse
import json
import pathlib
import re
import sys
import urllib.error
import urllib.request

import yaml

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
from upstream import latest, read_jsonl, version_key  # noqa: E402
import scene_visuals  # noqa: E402
CAT = ROOT / "catalog"
SRC = ROOT / "work" / "source"
CFG = yaml.safe_load((ROOT / "tools" / "catalog_config.yaml").read_text())
PUB = CFG["public_base"]

EXT = {
    "view": "https://stac-extensions.github.io/view/v1.0.0/schema.json",
    "proj": "https://stac-extensions.github.io/projection/v2.0.0/schema.json",
    "raster": "https://stac-extensions.github.io/raster/v2.0.0/schema.json",
    "file": "https://stac-extensions.github.io/file/v2.1.0/schema.json",
    "cube": "https://stac-extensions.github.io/datacube/v2.3.0/schema.json",
}
ZARR_TYPE = "application/vnd.zarr; version=3"
PRODUCTS = {
    "ortho_sr": ("Orthorectified surface reflectance", ["data", "reflectance"]),
    "ortho_radiance": ("Orthorectified top-of-atmosphere radiance", ["data"]),
    "basic_sr": ("Basic (unprojected swath) surface reflectance", ["data", "reflectance"]),
    "basic_radiance": ("Basic (unprojected swath) top-of-atmosphere radiance", ["data"]),
}
# Variable descriptions. Units come from the HDF5 `Unit` attributes; meanings from
# https://docs.planet.com/data/imagery/tanager/ and the item-type page, or are marked as
# undocumented.
VARS = {
    "toa_radiance": "Top-of-atmosphere (at-sensor) calibrated radiance, stored as float, no scaling.",
    "surface_reflectance": "Surface reflectance (unitless, no scaling; mostly 0-1, with values outside that range kept as Planet published them) from Planet's ISOFIT v2.9.5 optimal-estimation atmospheric correction.",
    "surface_reflectance_uncertainty": "Per-band uncertainty of surface_reflectance (the SR product's added error data).",
    "beta_cloud_mask": "Planet's beta cloud mask (1 = flagged). Planet labels the usable data mask as beta.",
    "beta_cirrus_mask": "Planet's beta cirrus mask (1 = flagged). Planet labels the usable data mask as beta.",
    "nodata_pixels": "Planet's no-data flag. Planet's public docs do not describe its values.",
    "sensor_zenith": "Sensor zenith angle.",
    "sensor_azimuth": "Sensor azimuth angle.",
    "sun_zenith": "Solar zenith angle.",
    "sun_azimuth": "Solar azimuth angle.",
    "sensor_to_ground_path_length": "Distance from the sensor to the ground pixel.",
    "aerosol_optical_depth": "Aerosol optical depth retrieved during atmospheric correction.",
    "column_water_vapour": "Column water vapour retrieved during atmospheric correction.",
    "time": "Pixel acquisition time (UTC).",
}
UNITS = {"Decimal Degrees": "deg", "Meters": "m", "W/(m^2 sr um)": "W/(m^2 sr um)", "g/cm^2": "g/cm^2"}
TITLES = {
    "ortho_visual": "Orthorectified visual RGB COG (Planet, linked in place)",
    "ortho_beta_udm": "Orthorectified beta usable data mask COG (Planet, linked in place)",
    "basic_beta_udm": "Basic beta usable data mask GeoTIFF (Planet, linked in place)",
    "geolocation_array": "Basic-product latitude/longitude geolocation GeoTIFF (Planet, linked in place)",
    "ortho_ql_ch4": "Methane quicklook COG, not quantitative (Planet, linked in place)",
    "ql_ch4_json": "Methane plume points GeoJSON (Planet, linked in place)",
    "recent_monthly_mosaic": "PlanetScope reference mosaic COG (Planet, linked in place)",
    "thumbnail": "Scene thumbnail (Planet)",
    "ortho_radiance_hdf5": "Original orthorectified radiance HDF5 (Planet; converted to ortho_radiance_zarr)",
    "ortho_sr_hdf5": "Original orthorectified surface reflectance HDF5 (Planet; converted to ortho_sr_zarr)",
    "basic_radiance_hdf5": "Original basic radiance HDF5 (Planet; converted to basic_radiance_zarr)",
    "basic_sr_hdf5": "Original basic surface reflectance HDF5 (Planet; converted to basic_sr_zarr)",
}
ITEM_PROPS = [
    "datetime", "title", "description", "platform", "constellation", "instruments", "gsd",
    "view:off_nadir", "view:azimuth", "view:sun_azimuth", "view:sun_elevation",
    "cloud_percent", "light_haze_percent", "quality_category", "collection_mode",
    "location_description", "notes", "plume_provider_ids", "license",
]


STATE = ROOT / "work" / "sync_state.json"


def synced(pid):
    """When this collection last changed, from Planet's side or by a restyle of its map images:
    tools/sync.py records it per collection in work/sync_state.json. Before the first sync,
    the initial crawl time."""
    if STATE.exists():
        rec = json.loads(STATE.read_text()).get("collections", {}).get(pid)
        if rec and rec.get("synced"):
            return rec["synced"]
    return CFG["synced"]


def item_updated(pid, iid):
    """When Planet last changed this item, or replaced one of its files: tools/sync.py records
    it per item. Before that record exists, the collection's time."""
    if STATE.exists():
        rec = json.loads(STATE.read_text()).get("collections", {}).get(pid, {})
        if iid in rec.get("item_updated", {}):
            return rec["item_updated"][iid]
    return synced(pid)


def capture_years(items):
    years = sorted({i["properties"]["datetime"][:4] for i in items})
    return years[0] if len(years) == 1 else f"{years[0]}-{years[-1]}"


def cat_id(pid):
    """This catalog's id for Planet collection `pid`."""
    return CFG["collections"][pid].get("id", pid)


def load_checksums(url=None):
    """({href: latest checksum row}, {(href, etag): row of every version}), from one read."""
    path = ROOT / "work" / "upstream_checksums.jsonl"
    if url:
        with urllib.request.urlopen(url, timeout=120) as r:
            text = r.read().decode()
    else:
        text = path.read_text()
    rows = read_jsonl(text)
    return latest(rows, "href"), {(r["href"], r.get("etag")): r for r in latest(rows, version_key).values()}


def browser(url):
    return CFG["browser"] + url.split("://", 1)[1]


def load_manifest(url=None):
    """{HDF5 href: its current store row}: of the rows of a file Planet replaced, one per
    conversion, the latest."""
    if url:
        with urllib.request.urlopen(url, timeout=120) as r:
            text = r.read().decode()
    else:
        text = (ROOT / "work" / "zarr_manifest.jsonl").read_text()
    return latest(read_jsonl(text), "href")


def load_visuals(url=None):
    """{collection/scene: the latest row} of the scene image table; empty when there is none."""
    if url:
        try:
            with urllib.request.urlopen(url, timeout=120) as r:
                text = r.read().decode()
        except urllib.error.HTTPError as exc:
            if exc.code in (403, 404):
                return {}
            raise
        return scene_visuals.parse_table(text)
    return scene_visuals.read_table()


def levels_text(m):
    """The overview pyramid tools/pyramid.py wrote, as one sentence for the asset description."""
    if not m.get("levels"):
        raise SystemExit(f"{m['rel']} has no overview pyramid in the manifest it was given (a stale local copy: tools/sync.py fetch)")
    shapes = ", ".join(f"`{lv['level']}` {lv['shape'][1]}x{lv['shape'][2]}" for lv in m["levels"])
    return (f"Overview pyramid (zarr-conventions multiscales layout in the root attributes): groups {shapes} "
            f"hold `{m['cube']}` averaged over 2x2, 4x4 and 8x8 pixels with the fill value skipped, in "
            "chunks of one band by up to 256x256 pixels for band maps, with `wavelength` and `fwhm` on every level. Open one with "
            "`xr.open_zarr(href, group=\"overview_4x\")`.")


def zarr_asset(m):
    product = m["asset"].removesuffix("_hdf5")
    title, roles = PRODUCTS[product]
    ydim, xdim = m["spatial"]["spatial:dimensions"]
    nb, ny, nx = m["shape"]
    wl = m["wavelength"]
    dims = {}
    if m["kind"] == "ortho":
        t = m["spatial"]["spatial:transform"]
        b = m["spatial"]["spatial:bbox"]
        epsg = int(m["crs"].split(":")[1])
        dims["x"] = {"type": "spatial", "axis": "x", "extent": [b[0], b[2]], "step": t[0], "reference_system": epsg}
        dims["y"] = {"type": "spatial", "axis": "y", "extent": [b[1], b[3]], "step": t[4], "reference_system": epsg}
    else:
        dims[ydim] = {"type": "along-track", "extent": [0, ny - 1], "step": 1,
                      "description": "Swath line index. Positions come from the 2D latitude and longitude coordinates."}
        dims[xdim] = {"type": "cross-track", "extent": [0, nx - 1], "step": 1,
                      "description": "Swath sample index. Positions come from the 2D latitude and longitude coordinates."}
    dims["wavelength"] = {"type": "spectral", "unit": "nm", "extent": [round(min(wl), 2), round(max(wl), 2)],
                          "description": f"{nb} band centre wavelengths, stored as the `wavelength` coordinate with `fwhm` beside it."}
    cvars, bands = {}, []
    for name, v in sorted(m["variables"].items()):
        unit = UNITS.get(v["units"]) if v["units"] else None
        if name == "time":
            unit = None
        cv = {"dimensions": v["dims"], "type": "data" if name == m["cube"] or name.startswith(m["cube"]) else "auxiliary",
              "description": VARS[name]}
        if unit:
            cv["unit"] = unit
        cvars[name] = cv
        band = {"name": name, "data_type": v["dtype"]}
        if v["nodata"] is not None:
            band["nodata"] = v["nodata"]
        if v["statistics"] and name != "time":
            band["statistics"] = {"minimum": round(v["statistics"]["minimum"], 6),
                                  "maximum": round(v["statistics"]["maximum"], 6)}
        if unit:
            band["unit"] = unit
        bands.append(band)
    a = {
        "href": f"{PUB}/{m['rel']}",
        "type": ZARR_TYPE,
        "title": f"{title} Zarr v3 store (converted by this mirror)",
        "description": (f"Zarr v3 conversion of Planet's `{m['asset']}` HDF5. Cube `{m['cube']}` has dims "
                        f"({', '.join(v for v in m['variables'][m['cube']]['dims'])}), inner chunks (8, 64, 64) "
                        "in shards of 8 bands by the full image. Values are unchanged; -9999 is the fill value. "
                        + levels_text(m)),
        "roles": roles,
        "file:size": m["bytes"],
        "proj:code": m["crs"],
        "proj:shape": [ny, nx],
        "cube:dimensions": dims,
        "cube:variables": cvars,
        "bands": bands,
    }
    if m["kind"] == "ortho":
        a["proj:transform"] = m["spatial"]["spatial:transform"]
    return product + "_zarr", a


# The columns of footprints.parquet, which tools/build_visuals.py writes.
FOOTPRINT_COLUMNS = [
    {"name": "id", "type": "string", "description": "Item id, Planet's scene id. Joins to items.parquet id."},
    {"name": "date", "type": "date", "description": "Acquisition date, UTC (the item's datetime)."},
    {"name": "month", "type": "int32", "description": "Acquisition month as YYYYMM, which the month style steps on."},
    {"name": "quality_category", "type": "string", "description": "Planet's quality_category: standard or test."},
    {"name": "collection_mode", "type": "string", "description": "Planet's collection_mode (imaging sensitivity mode)."},
    {"name": "cloud_percent", "type": "double", "description": "Planet's cloud_percent, 0 to 100."},
    {"name": "place", "type": "string", "description": "Planet's location_description, empty when it gives none."},
    {"name": "geometry", "type": "geometry", "description": "Planet's scene footprint polygon, WGS 84."},
    {"name": "bbox", "type": "struct", "description": "Footprint bounding box (xmin, ymin, xmax, ymax), the GeoParquet covering column."},
]

# Collection assets that tools/build_visuals.py owns; a rebuild here keeps them.
VISUAL_ASSETS = {"overview"}
MISSING = []  # upstream hrefs with no checksum yet; main() fails unless --allow-missing
DESCRIPTIONS = {
    "thumbnail": "Planet's PNG preview of the scene.",
}


SCENE_ID = re.compile(r"[0-9]{8}_[0-9]{6}_[0-9]{2}_[0-9a-f]{4}", re.ASCII)


def build_item(src, cid, manifest, sums, pid=None, visuals=None, stale_visuals=False):
    # Scene ids become paths and Markdown; accept only Planet's id pattern.
    if not SCENE_ID.fullmatch(src["id"]):
        raise SystemExit(f"unexpected scene id {src['id']!r}: check Planet's STAC before syncing it")
    p = src["properties"]
    props = {k: p[k] for k in ITEM_PROPS if k in p}
    if pid is not None:
        props["updated"] = item_updated(pid, src["id"])
    assets = {}
    for key, a in sorted(src["assets"].items()):
        a = {k: v for k, v in a.items() if k not in ("eo:bands", "bands")} if a.get("type") == "application/x-hdf5" else dict(a)
        if a.get("type") == "application/x-hdf5":
            a["roles"] = ["source"]
            m = manifest.get(a["href"])
            if m is None:
                raise SystemExit(f"{src['id']}: {key} has no converted store in the manifest")
            zk, za = zarr_asset(m)
            assets[zk] = za
        a["title"] = TITLES.get(key, key)
        if "description" not in a and key in DESCRIPTIONS:
            a["description"] = DESCRIPTIONS[key]
        s = sums.get(a["href"])
        if s is None:
            MISSING.append(a["href"])
        else:
            a["file:size"], a["file:checksum"] = s["size"], s["checksum"]
        assets[key] = a
    iid = src["id"]
    up_item = src["_source_href"]
    item = {
        "type": "Feature",
        "stac_version": "1.1.0",
        "stac_extensions": sorted(EXT.values()),
        "id": iid,
        "collection": cid,
        "geometry": src["geometry"],
        "bbox": src["bbox"],
        "properties": props,
        "links": [
            {"rel": "root", "href": "../../catalog.json", "type": "application/json"},
            {"rel": "parent", "href": "../collection.json", "type": "application/json"},
            {"rel": "collection", "href": "../collection.json", "type": "application/json"},
            {"rel": "canonical", "href": up_item, "type": "application/geo+json", "title": "This scene in Planet's STAC"},
            {"rel": "via", "href": up_item.replace("/data/stac/", "/data/stac/browser/"), "type": "text/html",
             "title": "This scene in Planet's STAC browser"},
            {"rel": "license", "href": "https://creativecommons.org/licenses/by/4.0/", "type": "text/html", "title": "CC BY 4.0"},
        ],
        "assets": dict(sorted(assets.items())),
    }
    scene_visuals.attach(item, cid, visuals or {}, allow_stale=stale_visuals)
    return item


def thumbnail_asset(cid):
    """A contact sheet of scene images (tools/contact_sheet.py), or a footprint map (tools/thumbnails.sh)."""
    if cid in CFG["visuals"]["contact_sheets"]:
        return {"href": "./thumbnail.png", "type": "image/png", "roles": ["thumbnail"],
                "title": "Contact sheet of six scenes",
                "description": "The centre squares of six scenes' true-colour map images (the item asset "
                               "`visual`), in a 3 by 2 grid: the scenes are scattered too widely for a map "
                               "of the collection to show any of them."}
    return {"href": "./thumbnail.png", "type": "image/png", "roles": ["thumbnail"],
            "title": "Scene footprints over a basemap",
            "description": "The default style rendered over Esri World Light Gray Base."}


def union_bbox(bbs):
    return [min(b[0] for b in bbs), min(b[1] for b in bbs), max(b[2] for b in bbs), max(b[3] for b in bbs)]


def build_collection(pid, src, items):
    cc = CFG["collections"][pid]
    cid = cat_id(pid)
    dts = sorted(i["properties"]["datetime"] for i in items)
    up = f"https://www.planet.com/data/stac/tanager-core-imagery/{pid}/collection.json"
    url = f"{PUB}/{cid}/collection.json"
    item_assets = {}
    for it in items:
        for k, a in it["assets"].items():
            if k not in item_assets:
                item_assets[k] = {kk: a[kk] for kk in ("type", "roles", "title") if kk in a}
    desc = (f"{src['description']}. This collection mirrors Planet's [{cc['title']}]"
            f"({CFG['upstream_browser']}{pid}/collection.json) collection: {len(items)} scenes, each with "
            "the radiance and (where Planet published it) surface reflectance HDF5 cubes converted to Zarr v3, "
            "and its COGs linked in place. "
            "The [README](README.md) describes the scenes and the [AGENTS.md](AGENTS.md) shows how to read them.\n\n"
            f"License: CC BY 4.0. Attribution required: \"{CFG['attribution']}\", where [YEAR] is the year of "
            "capture. The Zarr stores are adapted material: preface the attribution with \"Adapted from\".")
    links = [
        {"rel": "root", "href": "../catalog.json", "type": "application/json", "title": "Planet Tanager Core Imagery"},
        {"rel": "parent", "href": "../catalog.json", "type": "application/json", "title": "Planet Tanager Core Imagery"},
        {"rel": "self", "href": url, "type": "application/json"},
        {"rel": "describedby", "href": "./README.md", "type": "text/markdown", "title": f"{cc['title']} README"},
        {"rel": "agents", "href": "./AGENTS.md", "type": "text/markdown", "title": f"{cc['title']} agent guide"},
        {"rel": "via", "href": f"{CFG['upstream_browser']}{pid}/collection.json", "type": "text/html",
         "title": f"Planet's {cc['title']} collection in its STAC browser"},
        {"rel": "canonical", "href": up, "type": "application/json", "title": f"Planet's {cc['title']} STAC collection"},
        {"rel": "license", "href": "https://creativecommons.org/licenses/by/4.0/", "type": "text/html", "title": "CC BY 4.0"},
        {"rel": "related", "href": src["assets"]["product_specifications"]["href"], "type": "text/html",
         "title": "Tanager product specifications (Planet)"},
        {"rel": "alternate", "href": browser(url), "type": "text/html", "title": "Open in the data browser"},
        {"rel": "vcs", "href": CFG["repo"], "type": "text/html", "title": "Source repository"},
        {"rel": "issues", "href": CFG["repo"] + "/issues", "type": "text/html", "title": "Report a problem"},
        {"rel": "about", "href": CFG["hosting_page"], "type": "text/html", "title": "Hosting page on Source Cooperative"},
        {"rel": "pmtiles", "href": "./footprints.pmtiles", "type": "application/vnd.pmtiles",
         "title": "Scene footprints and centres (vector tiles)", "pmtiles:layers": ["footprints", "centres"]},
    ]
    for it in sorted(items, key=lambda i: i["id"]):
        links.append({"rel": "item", "href": f"./{it['id']}/{it['id']}.json", "type": "application/geo+json",
                      "title": it["properties"].get("location_description", it["id"])})
    gsd = [i["properties"]["gsd"] for i in items]
    col = {
        "type": "Collection",
        "stac_version": "1.1.0",
        "stac_extensions": ["https://schemas.portolan-sdi.org/portolan/v0.3.0/schema.json",
                            "https://stac-extensions.github.io/web-map-links/v1.3.0/schema.json", EXT["file"],
                            "https://stac-extensions.github.io/table/v1.2.0/schema.json"],
        "id": cid,
        "title": f"Tanager-1 {cc['title']}",
        "description": desc,
        "keywords": sorted(set(src.get("keywords", [])) | {"imaging spectroscopy", "zarr", "Planet", "Tanager-1"}),
        "license": "CC-BY-4.0",
        # Planet's text with [YEAR] filled in: the capture years of this collection's scenes.
        "attribution": CFG["attribution"].replace("[YEAR]", capture_years(items)),
        "providers": [CFG["producer"], CFG["host"]],
        "extent": {"spatial": {"bbox": [union_bbox([i["bbox"] for i in items])]},
                   "temporal": {"interval": [[dts[0], dts[-1]]]}},
        "updated": synced(pid),
        "summaries": {
            "platform": sorted({i["properties"]["platform"] for i in items}),
            "constellation": sorted({i["properties"]["constellation"] for i in items}),
            "gsd": {"minimum": min(gsd), "maximum": max(gsd)},
            "quality_category": sorted({i["properties"]["quality_category"] for i in items}),
            "collection_mode": sorted({i["properties"]["collection_mode"] for i in items}),
        },
        "item_assets": dict(sorted(item_assets.items())),
        "assets": {
            "items": {"href": "./items.parquet", "type": "application/vnd.apache.parquet",
                      "roles": ["collection-mirror"], "title": "stac-geoparquet index of this collection's items",
                      "description": "One row per item, Hilbert-sorted, generated from the item JSON. Asset hrefs are struct fields, such as assets.ortho_sr_zarr.href."},
            "thumbnail": thumbnail_asset(cid),
            # The rel:pmtiles link above, as an asset too: a data browser draws assets, never
            # links. tools/build_visuals.py writes the file and stamps its size and checksum.
            "pmtiles": {"href": "./footprints.pmtiles", "type": "application/vnd.pmtiles", "roles": ["visual"],
                        "title": "Scene footprints and centres (vector tiles)",
                        "description": "Planet's scene polygons (layer footprints) and one point per scene "
                                       "(layer centres), for the styles below.",
                        "pmtiles:layers": ["footprints", "centres"]},
            # The GeoParquet the PMTiles render (PORTO-FMT-062), from tools/build_visuals.py.
            "footprints": {"href": "./footprints.parquet", "type": "application/vnd.apache.parquet",
                           "roles": ["data"], "title": "Scene footprints and attributes (GeoParquet)",
                           "description": "One row per scene: the polygon and attributes footprints.pmtiles "
                                          "draws. Use items.parquet for the full item metadata.",
                           "table:primary_geometry": "geometry", "table:row_count": len(items),
                           "table:columns": FOOTPRINT_COLUMNS},
        },
        "links": links,
    }
    return col


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--manifest-url", help="read the Zarr manifest from this URL instead of work/")
    ap.add_argument("--checksums-url", help="read upstream checksums from this URL instead of work/")
    ap.add_argument("--visuals-url", help="read the scene image table from this URL instead of work/")
    ap.add_argument("--allow-stale-visuals", action="store_true",
                    help="CI: attach a scene image rendered from the item's source under older settings")
    ap.add_argument("--allow-missing", action="store_true", help="development: tolerate assets with no checksum")
    ap.add_argument("--items-only", action="store_true",
                    help="write the item JSON and leave collection.json alone (CI rebuilds items this way)")
    ap.add_argument("--only", action="append", help="build only these collections (development)")
    ap.add_argument("--tracked-only", action="store_true",
                    help="with --items-only: build only the items the tracked collection.json links, so a "
                         "scene Planet added since the last sync does not fail CI")
    a = ap.parse_args()
    ap_sums = a.checksums_url
    # The store manifest first, then the checksums in one read: a store is published only
    # after its checksum, so every store read here has its checksum in the later read.
    manifest = load_manifest(a.manifest_url)
    sums, every = load_checksums(ap_sums)
    visuals = load_visuals(a.visuals_url)
    # An HDF5 asset's size and checksum are those of the version its store was converted
    # from, which may lag the latest checksum while a replacement is being converted. A
    # store without one is left out of `sums`, so the item build reports it as missing.
    for href, m in manifest.items():
        v = every.get((href, m.get("source_etag")))
        if v is None:
            sums.pop(href, None)
        else:
            sums[href] = v
    total = 0
    for pid in CFG["collections"]:
        cid = cat_id(pid)
        if a.only and cid not in a.only:
            continue
        src = json.loads((SRC / pid / "collection.json").read_text())
        d = CAT / cid
        keep = None
        if a.tracked_only:
            tracked = json.loads((d / "collection.json").read_text())
            keep = {link["href"].split("/")[1] for link in tracked["links"] if link["rel"] == "item"}
        items = []
        for f in sorted((SRC / pid).glob("*.json")):
            if f.name == "collection.json" or (keep is not None and f.stem not in keep):
                continue
            items.append(build_item(json.loads(f.read_text()), cid, manifest, sums, pid, visuals, a.allow_stale_visuals))
        n_links = sum(1 for link in src["links"] if link["rel"] == "item")
        if keep is None:
            assert len(items) == n_links, (cid, len(items), n_links)
        elif len(items) != len(keep):
            raise SystemExit(f"{cid}: {len(keep) - len(items)} tracked items are no longer in Planet's STAC")
        d.mkdir(parents=True, exist_ok=True)
        for it in items:
            (d / it["id"]).mkdir(exist_ok=True)
            (d / it["id"] / f"{it['id']}.json").write_text(json.dumps(it, indent=1, ensure_ascii=False) + "\n")
        if a.items_only:
            total += len(items)
            print(f"{cid}: {len(items)} items")
            continue
        col = build_collection(pid, src, items)
        old = d / "collection.json"
        if old.exists():
            kept = {k: v for k, v in json.loads(old.read_text())["assets"].items() if k in VISUAL_ASSETS or k.startswith("style-")}
            for k in ("items", "thumbnail", "pmtiles", "footprints"):
                prev = json.loads(old.read_text())["assets"].get(k, {})
                for f in ("file:size", "file:checksum"):
                    if f in prev:
                        col["assets"][k][f] = prev[f]
            col["assets"] = dict(sorted({**col["assets"], **kept}.items()))
        old.write_text(json.dumps(col, indent=2, ensure_ascii=False) + "\n")
        total += len(items)
        print(f"{cid}: {len(items)} items")
    print(f"{total} items")
    if MISSING:
        print(f"{len(MISSING)} upstream assets have no checksum yet", file=sys.stderr)
        if not a.allow_missing:
            return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
