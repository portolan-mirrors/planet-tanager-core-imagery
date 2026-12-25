"""Write the root catalog.json and every README.md from the generated collections and items.

Run after tools/build_catalog.py. The root AGENTS.md is hand-written; the collection AGENTS.md files are generated here.
Counts, dates and sizes in the READMEs come from the generated STAC, so they cannot drift
from it. The build is deterministic.
"""
import collections
import json
import pathlib
import sys

import yaml

ROOT = pathlib.Path(__file__).resolve().parent.parent
CAT = ROOT / "catalog"
CFG = yaml.safe_load((ROOT / "tools" / "catalog_config.yaml").read_text())
PUB = CFG["public_base"]
TITLE = "Planet Tanager Core Imagery"
# The store the root quickstart reads.
QUICK_SCENE = "20241004_081921_28_4001"
QUICK = f"{PUB}/data/{QUICK_SCENE}/{QUICK_SCENE}_ortho_sr.zarr"


def quick_where(cols):
    """Where the quickstart scene is now: the themes that list it, and whether its item still
    links the quickstart's store. The store itself stays published either way."""
    holders = [(cid, col) for cid, (col, items, _p) in cols.items() if any(i["id"] == QUICK_SCENE for i in items)]
    if not holders:
        return ", which Planet no longer lists; its store stays published"
    links = " and ".join(f"[{col['title']}]({cid}/README.md)" for cid, col in holders)
    item = next(i for i in cols[holders[0][0]][1] if i["id"] == QUICK_SCENE)
    href = item["assets"].get("ortho_sr_zarr", {}).get("href")
    if href == QUICK:
        return f", in {links}"
    return (f", in {links}. Planet has since replaced or withdrawn its surface reflectance file, so the item "
            "no longer links this store, which stays published")


def browser(url):
    return CFG["browser"] + url.split("://", 1)[1]


def nav(json_url):
    return (f"[Open in data browser]({browser(json_url)}) · [Source repository]({CFG['repo']}) · "
            f"[Report a problem]({CFG['repo']}/issues) · [Hosting repository]({CFG['hosting_page']})")


def load():
    cols = {}
    for pid, cc in CFG["collections"].items():
        cid = cc.get("id", pid)
        if not (CAT / cid / "collection.json").exists():
            raise SystemExit(f"{cid} has not been built: run tools/build_catalog.py first")
        col = json.loads((CAT / cid / "collection.json").read_text())
        items = [json.loads((CAT / cid / link["href"]).read_text()) for link in col["links"] if link["rel"] == "item"]
        cols[cid] = (col, items, pid)
    return cols


def plain(text):
    """Planet-supplied text, made inert in Markdown: no backticks (so no code block that
    tests/test_queries.py would run), no table-breaking pipes, one line."""
    return " ".join(str(text).replace("`", "'").replace("|", "/").split())


def n_bands(za):
    """Band count of a Zarr asset, from its cube:dimensions wavelength description."""
    return int(za["cube:dimensions"]["wavelength"]["description"].split()[0])


def gb(n):
    return f"{n / 1e9:,.1f} GB"


def zarr_bytes(items):
    seen = {}
    for it in items:
        for a in it["assets"].values():
            if a["type"].startswith("application/vnd.zarr"):
                seen[a["href"]] = a["file:size"]
    return seen


ATTRIB = (
    "Planet publishes this data under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). "
    "The description of Planet's [Tanager Core Imagery catalog]"
    "(https://www.planet.com/data/stac/tanager-core-imagery/catalog.json) sets the attribution:\n\n"
    "> {rule}\n\n"
    "So a reuser of the Zarr stores in this mirror, which are adapted material, writes for a 2025 scene: "
    "\"Adapted from Tanager STAC Data, available at www.planet.com/data/stac © 2025 Planet Labs PBC. "
    "All Rights Reserved\". The year is the first four digits of the scene id."
)

ROOT_DESC = (
    "A mirror of Planet's open Tanager Core Imagery: hyperspectral scenes from the Tanager-1 imaging "
    "spectrometer, about 426 bands from 380 to 2500 nm at 30 m, grouped in Planet's nine theme collections. "
    "Each scene's radiance and surface reflectance HDF5 cubes are converted to Zarr v3 with wavelength "
    "coordinates; its visual, usable-data-mask and geolocation COGs are linked in place at Planet's bucket, "
    "and each scene has a true-colour map image in Web Mercator, rendered by this mirror from its reflectance. "
    "Read the [README](README.md) first and the [AGENTS.md](AGENTS.md) before querying.\n\n"
    "License: CC BY 4.0. Attribution required: \"" + CFG["attribution"] + "\", where [YEAR] is the year "
    "of capture; preface it with \"Adapted from\" for the Zarr stores."
)


def root_catalog(cols):
    links = [
        {"rel": "self", "href": f"{PUB}/catalog.json", "type": "application/json"},
        {"rel": "root", "href": "./catalog.json", "type": "application/json", "title": TITLE},
        {"rel": "icon", "href": "./_assets/icon.png", "type": "image/png", "title": "Tanager spectrum icon"},
        {"rel": "describedby", "href": "./README.md", "type": "text/markdown", "title": "Catalog README"},
        {"rel": "agents", "href": "./AGENTS.md", "type": "text/markdown", "title": "Catalog agent guide"},
        {"rel": "via", "href": CFG["upstream_browser"] + "catalog.json", "type": "text/html",
         "title": "Planet's Tanager Core Imagery catalog in its STAC browser"},
        {"rel": "canonical", "href": CFG["upstream_root"], "type": "application/json",
         "title": "Planet's Tanager Core Imagery STAC catalog"},
        {"rel": "license", "href": "https://creativecommons.org/licenses/by/4.0/", "type": "text/html", "title": "CC BY 4.0"},
        {"rel": "alternate", "href": browser(f"{PUB}/catalog.json"), "type": "text/html", "title": "Open in the data browser"},
        {"rel": "vcs", "href": CFG["repo"], "type": "text/html", "title": "Source repository"},
        {"rel": "issues", "href": CFG["repo"] + "/issues", "type": "text/html", "title": "Report a problem"},
        {"rel": "about", "href": CFG["hosting_page"], "type": "text/html", "title": "Hosting page on Source Cooperative"},
    ]
    for cid, (col, items, pid) in cols.items():
        links.append({"rel": "child", "href": f"./{cid}/collection.json", "type": "application/json", "title": col["title"]})
    return {
        "type": "Catalog",
        "stac_version": "1.1.0",
        "stac_extensions": ["https://schemas.portolan-sdi.org/portolan/v0.3.0/schema.json"],
        "id": CFG["slug"],
        "title": TITLE,
        "description": ROOT_DESC,
        "updated": max(col["updated"] for col, _items, _pid in cols.values()),
        "links": links,
    }


def root_readme(cols):
    scenes = {}
    allz = {}
    for cid, (col, items, pid) in cols.items():
        for it in items:
            scenes.setdefault(it["id"], set()).add(cid)
        allz.update(zarr_bytes(items))
    n_items = sum(len(v[1]) for v in cols.values())
    multi = sum(1 for v in scenes.values() if len(v) > 1)
    dts = sorted(it["properties"]["datetime"] for _, items, _p in cols.values() for it in items)
    rows = []
    for cid, (col, items, pid) in cols.items():
        d = sorted(i["properties"]["datetime"][:10] for i in items)
        rows.append(f"| [{col['title']}]({browser(PUB + '/' + cid + '/collection.json')}) | {len(items)} | "
                    f"{d[0]} to {d[-1]} | [README]({cid}/README.md) · [AGENTS.md]({cid}/AGENTS.md) |")
    table = "\n".join(rows)
    return f"""# {TITLE}

{nav(PUB + '/catalog.json')}

Tanager-1 is Planet's imaging spectrometer. Planet's [Tanager documentation](https://docs.planet.com/data/imagery/tanager/) says it captures "approximately 426 Bands with ~5 nm spacing between an approximate range of 380-2500 nm at 30 meters per pixel resolution", and that the first satellite launched in August 2024. Each pixel of a scene holds a full spectrum from the violet to the shortwave infrared, so a reader can tell minerals, crops, water and gas plumes apart by their absorption features rather than by colour alone.

Planet releases a sample of Tanager scenes as open data in its [Tanager Core Imagery STAC catalog]({CFG['upstream_browser']}catalog.json). This catalog mirrors all of it: {len(scenes)} distinct scenes acquired from {dts[0][:10]} to {dts[-1][:10]}, filed in Planet's nine theme collections. {multi} scenes appear in two themes, so the collections hold {n_items} items in total. A scene in two themes points at the same Zarr stores from both.

## What this mirror adds

Planet publishes the spectral cubes as HDF-EOS5 files, which a reader can open in parts only through an HDF5 library over range requests, and which map clients do not read. This mirror converts every one of them to a [Zarr v3](https://zarr.dev/) store that clients read in parts over HTTPS: {len(allz)} stores, {gb(sum(allz.values()))} in total. Each scene has up to four, one per HDF5 file Planet published (a scene without surface reflectance has only the two radiance stores):

| Asset key | Product | Grid |
|---|---|---|
| `ortho_sr_zarr` | Surface reflectance with its per-band uncertainty | Orthorectified, UTM, 30 m |
| `ortho_radiance_zarr` | Top-of-atmosphere radiance | Orthorectified, UTM, 30 m |
| `basic_sr_zarr` | Surface reflectance with its per-band uncertainty | Unprojected swath with latitude/longitude arrays |
| `basic_radiance_zarr` | Top-of-atmosphere radiance | Unprojected swath with latitude/longitude arrays |

Values are copied unchanged. The band centre `wavelength` (nm) is the dimension coordinate of each cube, with the band `fwhm` (nm) beside it, so `ds.sel(wavelength=2200, method="nearest")` picks a band. The masks, view and sun angles, path length and (for reflectance) aerosol optical depth and water vapour from the HDF5 file are in the same store. The [agent guide](AGENTS.md) documents the layout, chunking and georeferencing.

The visual RGB, usable data mask and geolocation COGs, the original HDF5 files, the thumbnails and, for most scenes Planet filed under methane, the methane quicklooks stay at Planet's Google Cloud bucket. The items link them in place, with the HDF5 files under the `source` role.

For the map, this mirror renders each scene's surface reflectance at the bands nearest 665, 565 and 490 nm, the red, green and blue Planet's product specification gives for its own visual product, into an 8-bit RGBA COG in Web Mercator (the item asset `visual`), on one fixed stretch per collection. Each collection's `overview.tif` is a mosaic of those images. The [agent guide](AGENTS.md#map-images-and-overviews) gives the stretches and why there is no false-colour image.

## Quickstart

The spectrum of one pixel, read straight from a published store with [xarray](https://xarray.dev/). It fetches a few megabytes of the {gb(allz[QUICK]) + ' ' if QUICK in allz else ''}store.

The examples need `pip install 'xarray>=2025.1' 'zarr>=3.1' fsspec aiohttp requests dask`, plus `pyproj` and `duckdb` for the [agent guide](AGENTS.md)'s recipes.

```python
import xarray as xr

url = ("{PUB}/data/"
       "20241004_081921_28_4001/20241004_081921_28_4001_ortho_sr.zarr")
ds = xr.open_zarr(url)
spectrum = ds.surface_reflectance.sel(x=622665, y=3907005, method="nearest").compute()
print(spectrum.sel(wavelength=[450, 550, 860, 1650, 2200], method="nearest").values.round(3))
```

The point is in UTM zone 37N (EPSG:32637), in the scene near Deir ez-Zor, Syria{quick_where(cols)}. The query prints `[0.135 0.241 0.371 0.419 0.368]`.

Every store also has an overview pyramid of its main cube, in groups `overview_2x`, `overview_4x` and `overview_8x` (averages over 2x2, 4x4 and 8x8 pixels, fill value skipped, `wavelength` and `fwhm` on every level), declared in the root `multiscales` attribute. A band map from the 4x level:

```python
import xarray as xr

url = ("{PUB}/data/"
       "20241004_081921_28_4001/20241004_081921_28_4001_ortho_sr.zarr")
lv = xr.open_zarr(url, group="overview_4x")
nir = lv.surface_reflectance.sel(wavelength=860, method="nearest").compute()
print(nir.shape, lv.attrs["spatial:transform"][0])
```

It prints `(260, 236) 120.0`: at 4x a pixel is 120 m. The [agent guide](AGENTS.md#overviews) describes the levels.

## Collections

| Collection | Items | Acquired | Docs |
|---|---|---|---|
{table}

## License and attribution

{ATTRIB.format(rule=CFG['attribution_rule'])}

## Provenance

The producer of every product is [Planet Labs PBC](https://www.planet.com). Planet's [Tanager documentation](https://docs.planet.com/data/imagery/tanager/) says the radiance is converted from digital numbers "into physical radiance units (W/(m²_sr_μm))", and that per-pixel surface reflectance "values are calculated using the ISOFIT (v2.9.5) (Imaging Spectrometer Optimal FITting) python package".

This catalog is a mirror, not Planet's publication. It is rebuilt from Planet's STAC: each collection's `updated` field gives the time of its last sync. The [source repository]({CFG['repo']}) holds the scripts: `tools/crawl_source.py` reads Planet's STAC, `tools/convert_all.py` and `tools/convert_zarr.py` download and convert each HDF5 file, `tools/upload_zarr.py` uploads the stores, and `tools/build_catalog.py` and `tools/build_docs.py` write the STAC and these pages. A scheduled job checks Planet's STAC every day and adds new scenes; see [how this mirror stays current]({CFG['repo']}#how-this-mirror-stays-current).

## Known limitations

- Planet labels the usable data masks "(in beta)". Its public docs describe neither the values of `nodata_pixels` nor the cloud and cirrus mask algorithms.
- {sum(1 for _, items, _p in cols.values() for i in items if i['properties']['quality_category'] == 'test')} of the {n_items} items have `quality_category` `test`. Planet's [TanagerScene page](https://docs.planet.com/data/imagery/tanager/item-types/tanagerscene/) says an image is "test" quality when it fails one of "sun altitude greater than or equal to 10 degrees, off nadir view angle less than 20 degrees, and saturated pixels fewer than 20%".
- Planet's methane quicklook (`ortho_ql_ch4`) is, in its own asset description, "not quantitative".
- The basic stores are not on a map grid. Their pixel positions come from the latitude and longitude arrays, so a reader cannot select a pixel by coordinate with `sel` alone. The [agent guide](AGENTS.md) shows how.
- The Zarr stores follow most of Portolan's draft [Zarr profile](https://github.com/portolan-sdi/portolan-spec/blob/main/specs/incubating/zarr.md), but not all of it. Their full-resolution inner chunks are 64 pixels on a side, below the profile's suggested 256, to keep a pixel spectrum to a read of a few megabytes; the overview levels use chunks of 256, or the whole level side where a level is smaller. The profile counts the coarsest level's chunks over the spatial extent; with one band per chunk, each 8x level is one or two chunks per band. The profile is incubating and is not part of Portolan conformance yet.
- Planet's scene footprints are its own. This mirror did not recompute them from the valid pixels.

## Contact

Questions about this mirror go to [nissim@radiant.earth](mailto:nissim@radiant.earth) or the [issue tracker]({CFG['repo']}/issues). Questions about the data itself go to [Planet](https://www.planet.com/contact-sales/).
"""


def collection_readme(cid, col, items, cols, pid):
    cc = CFG["collections"][pid]
    url = f"{PUB}/{cid}/collection.json"
    others = collections.Counter()
    for ocid, (_, oitems, _p) in cols.items():
        if ocid == cid:
            continue
        ids = {i["id"] for i in oitems}
        n = sum(1 for i in items if i["id"] in ids)
        if n:
            others[ocid] = n
    shared = ("Planet also files some of them in other themes: "
              + ", ".join(f"{n} with [{cols[o][0]['title']}](../{o}/README.md)" for o, n in others.most_common()) + "."
              if others else "Planet files none of them in another theme.")
    rows = []
    for it in sorted(items, key=lambda i: i["properties"]["datetime"]):
        p = it["properties"]
        rows.append(f"| `{it['id']}` | {p['datetime'][:10]} | {plain(p.get('location_description', ''))} | "
                    f"{plain(p['quality_category'])} | {plain(p['collection_mode'].replace('_', ' '))} | "
                    f"{plain(p['cloud_percent'])} |")
    modes = collections.Counter(i["properties"]["collection_mode"] for i in items)
    z = zarr_bytes(items)
    theme = cc.get("theme", "").strip()
    first = next((i for i in sorted(items, key=lambda i: i["id"]) if "ortho_sr_zarr" in i["assets"]),
                 sorted(items, key=lambda i: i["id"])[0])
    za = first["assets"].get("ortho_sr_zarr") or first["assets"]["ortho_radiance_zarr"]
    var = "surface_reflectance" if "ortho_sr_zarr" in first["assets"] else "toa_radiance"
    t = za["proj:transform"]
    ny, nx = za["proj:shape"]
    test = sorted(i["id"] for i in items if i["properties"]["quality_category"] == "test")
    no_sr = sorted(i["id"] for i in items if "ortho_sr_zarr" not in i["assets"])
    limits = []
    if test:
        limits.append(f"- {len(test)} of the {len(items)} scenes {'has' if len(test) == 1 else 'have'} Planet's `quality_category` `test`, which Planet gives "
                      "an image that misses its sun-altitude, off-nadir or saturation thresholds: "
                      + ", ".join(f"`{x}`" for x in test) + ".")
    if no_sr:
        limits.append("- Planet published no surface reflectance for " + ", ".join(f"`{x}`" for x in no_sr)
                      + "; only the radiance stores exist for " + ("it." if len(no_sr) == 1 else "them."))
    ov = col["assets"]["overview"]["gsd"]
    if cid in CFG["visuals"]["contact_sheets"]:
        limits.append("- The thumbnail is a contact sheet of six scenes' centres, not a map of the collection. "
                      f"`overview.tif` is the mosaic of the scenes' map images at {ov:g} m Web Mercator pixels, and "
                      "each item's `visual` is the scene at its 30 m ground pixel.")
    else:
        limits.append("- The thumbnail is a locator map of the scene footprints, not imagery. `overview.tif` is the "
                      f"mosaic of the scenes' map images at {ov:g} m Web Mercator pixels, and each item's `visual` is the "
                      "scene at its 30 m ground pixel.")
    limits.append("- The scenes are the ones Planet chose to release for this theme, not a survey of it. See the "
                  "[catalog README](../README.md#known-limitations) for the limitations every collection shares.")
    places = list(dict.fromkeys(plain(i["properties"].get("location_description", "")) for i in
                                sorted(items, key=lambda i: i["properties"]["datetime"]) if i["properties"].get("location_description")))
    cx, cy = t[2] + t[0] * (nx // 2 + 0.5), t[5] + t[4] * (ny // 2 + 0.5)
    return f"""# {col['title']}

{nav(url)}

{plain(col['description'].split('. This collection mirrors')[0])}. This collection mirrors Planet's [{cc['title']}]({CFG['upstream_browser']}{pid}/collection.json) collection from its open [Tanager Core Imagery]({CFG['upstream_browser']}catalog.json) release. {theme}

It holds {len(items)} scenes acquired from {min(i['properties']['datetime'] for i in items)[:10]} to {max(i['properties']['datetime'] for i in items)[:10]}. {("Planet describes the places as " + "; ".join(places[:8]) + (f"; and {len(places) - 8} more" if len(places) > 8 else "") + ".") if places else ""} {shared} Their Zarr stores, {len(z)} of them and {gb(sum(z.values()))} in total, live once under `data/`, and an item filed in two themes points at the same stores from both. Imaging modes ([defined in the agent guide](../AGENTS.md#imaging-modes)): {', '.join(f'{n} {plain(m.replace("_", " "))}' for m, n in modes.most_common())}.

## Scenes

| Scene id | Date | Place (Planet's description) | Quality | Mode | Cloud % |
|---|---|---|---|---|---|
{chr(10).join(rows)}

## Assets of each scene

Each item has a Zarr v3 store, converted by this mirror, for each HDF5 file Planet published: `ortho_sr_zarr`, `ortho_radiance_zarr`, `basic_sr_zarr` and `basic_radiance_zarr` (a scene without surface reflectance has only the two radiance stores), and Planet's own files linked in place: the visual RGB COG, the usable data masks, the geolocation array, the thumbnail and the original HDF5 files. It also has `visual`, a true-colour map image that this mirror renders from the reflectance (from Planet's visual COG for a scene without reflectance). The [catalog README](../README.md) describes the stores, and the [agent guide](AGENTS.md) has queries for this collection.

`items.parquet` indexes the items as [stac-geoparquet](https://github.com/stac-utils/stac-geoparquet), `footprints.pmtiles` draws the scene footprints in the data browser, and `footprints.parquet` holds the same polygons and attributes as GeoParquet.

## Quickstart

The examples need `pip install 'xarray>=2025.1' 'zarr>=3.1' fsspec aiohttp requests dask`. The spectrum at the centre pixel of scene `{first['id']}`:

```python
import xarray as xr

ds = xr.open_zarr("{za['href']}")
px = ds.{var}.sel(x={cx:.0f}, y={cy:.0f}, method="nearest").compute()
print(px.sizes["wavelength"])
```

It prints `{n_bands(za)}`, one value per band. Values outside the scene's footprint are NaN.

A band map of the same scene from its 4x overview level (2x, 4x and 8x levels are in every store; the [catalog agent guide](../AGENTS.md#overviews) describes them):

```python
import xarray as xr

lv = xr.open_zarr("{za['href']}", group="overview_4x")
band = lv.{var}.sel(wavelength=860, method="nearest").compute()
print(band.shape)
```

It prints `({-(-ny // 4)}, {-(-nx // 4)})`, a quarter of the {ny} by {nx} full-resolution grid on each side.

## Known limitations

{chr(10).join(limits)}

## License and attribution

CC BY 4.0. Attribution: "{CFG['attribution']}", with [YEAR] the year of capture, prefaced with "Adapted from" for the Zarr stores. See the [catalog README](../README.md#license-and-attribution).

## Provenance

Produced by [Planet Labs PBC](https://www.planet.com), mirrored from Planet's [{cc['title']} STAC collection](https://www.planet.com/data/stac/tanager-core-imagery/{pid}/collection.json). The `updated` field of [collection.json](./collection.json) gives the time of the last sync. The Zarr stores are conversions of Planet's HDF5 files with unchanged values. See the [catalog README](../README.md#provenance) for the scripts.
"""


def collection_agents(cid, col, items, cols, pid):
    url = f"{PUB}/{cid}/items.parquet"
    crs = collections.Counter(i["assets"]["ortho_radiance_zarr"]["proj:code"] for i in items)
    no_sr = sorted(i["id"] for i in items if "ortho_sr_zarr" not in i["assets"])
    test = sorted(i["id"] for i in items if i["properties"]["quality_category"] == "test")
    notes = [(i["id"], i["properties"]["notes"]) for i in sorted(items, key=lambda i: i["id"]) if i["properties"].get("notes")]
    related = []
    for ocid, (ocol, oitems, _p) in cols.items():
        if ocid != cid:
            n = len({i["id"] for i in items} & {i["id"] for i in oitems})
            if n:
                related.append(f"[{ocol['title']}](../{ocid}/AGENTS.md) ({n})")
    pick = sorted(items, key=lambda i: (i["properties"]["cloud_percent"], i["id"]))[0]
    za = pick["assets"].get("ortho_sr_zarr") or pick["assets"]["ortho_radiance_zarr"]
    var = "surface_reflectance" if "ortho_sr_zarr" in pick["assets"] else "toa_radiance"
    t, (ny, nx) = za["proj:transform"], za["proj:shape"]
    cx, cy = t[2] + t[0] * (nx // 2 + 0.5), t[5] + t[4] * (ny // 2 + 0.5)
    lines = [f"# AGENTS.md: {col['title']}", "",
             f"Collection `{cid}`, Planet's `{pid}` theme. The [catalog agent guide](../AGENTS.md) documents the store "
             "layout, chunking and georeferencing that every collection shares. This file lists what is particular "
             "to this one. It is generated by `tools/build_docs.py` from the items.", "",
             "## Scenes", "",
             "List them, with their stores, from `items.parquet`:", "",
             "```sql",
             "SELECT id, datetime, location_description, quality_category,",
             "       assets.ortho_radiance_zarr.href AS ortho_radiance" if not any("ortho_sr_zarr" in i["assets"] for i in items)
             else "       assets.ortho_sr_zarr.href AS ortho_sr",
             f"FROM read_parquet('{url}')",
             "ORDER BY datetime;",
             "```", "",
             f"It returns `{len(items)}` rows, one per scene.", ""]
    lines += ["## Projections", "",
              "Each ortho store is in the UTM zone of its scene. In this collection: "
              + ", ".join(f"`{c}` ({n} scene{'s' if n > 1 else ''})" for c, n in crs.most_common()) + ".", ""]
    lines += ["## Recipe", "",
              f"Scene `{pick['id']}` has the least cloud here ({pick['properties']['cloud_percent']} %). The spectrum at its "
              "centre pixel, and the band nearest 860 nm as a map:", "",
              "```python", "import xarray as xr", "",
              f'ds = xr.open_zarr("{za["href"]}")',
              f"spectrum = ds.{var}.sel(x={cx:.0f}, y={cy:.0f}, method='nearest').compute()",
              f"nir = ds.{var}.sel(wavelength=860, method='nearest').compute()",
              "print(spectrum.sizes['wavelength'], nir.shape)", "```", "",
              f"It prints `{n_bands(za)} ({ny}, {nx})`: the spectrum has one value per band, and the map is the full grid.", ""]
    q = ["## Watch for", ""]
    if test:
        q.append(f"- {len(test)} scene{'s have' if len(test) > 1 else ' has'} `quality_category` `test`: " + ", ".join(f"`{t}`" for t in test) + ".")
    if no_sr:
        q.append("- Planet published no surface reflectance for " + ", ".join(f"`{t}`" for t in no_sr)
                 + (", so these items have" if len(no_sr) > 1 else ", so its item has") + " only the radiance stores.")
    # One bullet per distinct note, listing the scenes that carry it.
    by_note = {}
    for iid, note in notes:
        by_note.setdefault(plain(note), []).append(iid)
    for note, ids in by_note.items():
        q.append("- Planet's note on " + ", ".join(f"`{i}`" for i in ids) + f": \"{note}\"")
    if len(q) == 2:
        q.append("- Nothing beyond the catalog-wide quirks in the [catalog agent guide](../AGENTS.md#quirks).")
    lines += q + [""]
    lines += ["## Related collections", "",
              ("Scenes shared with other themes, by count: " + ", ".join(related) + ". The shared items point at the same stores.")
              if related else "No scene in this collection is filed in another theme.", ""]
    return "\n".join(lines)


def main():
    cols = load()
    (CAT / "catalog.json").write_text(json.dumps(root_catalog(cols), indent=2, ensure_ascii=False) + "\n")
    (CAT / "README.md").write_text(root_readme(cols))
    for cid, (col, items, pid) in cols.items():
        (CAT / cid / "README.md").write_text(collection_readme(cid, col, items, cols, pid))
        (CAT / cid / "AGENTS.md").write_text(collection_agents(cid, col, items, cols, pid))
    print("wrote root catalog.json and", 1 + len(cols), "READMEs")


if __name__ == "__main__":
    sys.exit(main())
