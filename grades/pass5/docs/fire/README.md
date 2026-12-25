# Tanager-1 Fire

[Open in data browser](https://browser.portolan-sdi.org/#/external/data.source.coop/portolan-mirrors/planet-tanager-core-imagery/fire/collection.json) · [Source repository](https://github.com/portolan-mirrors/planet-tanager-core-imagery) · [Report a problem](https://github.com/portolan-mirrors/planet-tanager-core-imagery/issues) · [Hosting repository](https://source.coop/portolan-mirrors/planet-tanager-core-imagery)

Basic (georeferenced, unprojected) and ortho (georeferenced, projected) core imagery data products from Tanager-1 for Fire applications. This collection mirrors Planet's [Fire](https://www.planet.com/data/stac/browser/tanager-core-imagery/fire/collection.json) collection from its open [Tanager Core Imagery](https://www.planet.com/data/stac/browser/tanager-core-imagery/catalog.json) release. 

It holds 11 scenes acquired from 2024-12-15 to 2025-09-20. Planet describes the places as Malibu, Los Angeles County, California, United States; Los Angeles County, California, United States; Unincorporated Santa Monica Mountains, Los Angeles County, California, United States; Sevier County, Utah, United States; Valencia, Los Angeles County, California, 91383, United States; Piute County, Utah, United States. Planet also files some of them in other themes: 10 with [Tanager-1 Natural Lands](../natural-lands/README.md), 1 with [Tanager-1 Urban](../urban/README.md). Their Zarr stores, 44 of them and 47.0 GB in total, live once under `data/`, and an item filed in two themes points at the same stores from both. Imaging modes ([defined in the agent guide](../AGENTS.md#imaging-modes)): 7 standard sensitivity, 4 maximum sensitivity.

## Scenes

| Scene id | Date | Place (Planet's description) | Quality | Mode | Cloud % |
|---|---|---|---|---|---|
| `20241215_185916_33_4001` | 2024-12-15 | Malibu, Los Angeles County, California, United States | test | maximum sensitivity | 0 |
| `20250123_185507_64_4001` | 2025-01-23 | Los Angeles County, California, United States | test | standard sensitivity | 1 |
| `20250123_185518_92_4001` | 2025-01-23 | Unincorporated Santa Monica Mountains, Los Angeles County, California, United States | test | standard sensitivity | 0 |
| `20250407_192229_16_4001` | 2025-04-07 | Los Angeles County, California, United States | standard | standard sensitivity | 0 |
| `20250407_192235_24_4001` | 2025-04-07 | Los Angeles County, California, United States | standard | standard sensitivity | 0 |
| `20250724_190927_83_4001` | 2025-07-24 | Sevier County, Utah, United States | standard | standard sensitivity | 2 |
| `20250726_192343_21_4001` | 2025-07-26 | Valencia, Los Angeles County, California, 91383, United States | standard | maximum sensitivity | 1 |
| `20250726_192422_87_4001` | 2025-07-26 | Unincorporated Santa Monica Mountains, Los Angeles County, California, United States | standard | maximum sensitivity | 1 |
| `20250902_190116_02_4001` | 2025-09-02 | Sevier County, Utah, United States | standard | standard sensitivity | 22 |
| `20250902_190121_86_4001` | 2025-09-02 | Piute County, Utah, United States | standard | standard sensitivity | 43 |
| `20250920_193207_61_4001` | 2025-09-20 | Malibu, Los Angeles County, California, United States | standard | maximum sensitivity | 42 |

## Assets of each scene

Each item has a Zarr v3 store, converted by this mirror, for each HDF5 file Planet published: `ortho_sr_zarr`, `ortho_radiance_zarr`, `basic_sr_zarr` and `basic_radiance_zarr` (a scene without surface reflectance has only the two radiance stores), and Planet's own files linked in place: the visual RGB COG, the usable data masks, the geolocation array, the thumbnail and the original HDF5 files. It also has `visual`, a true-colour map image that this mirror renders from the reflectance (from Planet's visual COG for a scene without reflectance). The [catalog README](../README.md) describes the stores, and the [agent guide](AGENTS.md) has queries for this collection.

`items.parquet` indexes the items as [stac-geoparquet](https://github.com/stac-utils/stac-geoparquet), `footprints.pmtiles` draws the scene footprints in the data browser, and `footprints.parquet` holds the same polygons and attributes as GeoParquet.

## Quickstart

The examples need `pip install 'xarray>=2025.1' 'zarr>=3.1' fsspec aiohttp requests dask`. The spectrum at the centre pixel of scene `20241215_185916_33_4001`:

```python
import xarray as xr

ds = xr.open_zarr("https://data.source.coop/portolan-mirrors/planet-tanager-core-imagery/data/20241215_185916_33_4001/20241215_185916_33_4001_ortho_sr.zarr")
px = ds.surface_reflectance.sel(x=341205, y=3765105, method="nearest").compute()
print(px.sizes["wavelength"])
```

It prints `426`, one value per band. Values outside the scene's footprint are NaN.

A band map of the same scene from its 4x overview level (2x, 4x and 8x levels are in every store; the [catalog agent guide](../AGENTS.md#overviews) describes them):

```python
import xarray as xr

lv = xr.open_zarr("https://data.source.coop/portolan-mirrors/planet-tanager-core-imagery/data/20241215_185916_33_4001/20241215_185916_33_4001_ortho_sr.zarr", group="overview_4x")
band = lv.surface_reflectance.sel(wavelength=860, method="nearest").compute()
print(band.shape)
```

It prints `(179, 198)`, a quarter of the 713 by 791 full-resolution grid on each side.

## Known limitations

- 3 of the 11 scenes have Planet's `quality_category` `test`, which Planet gives an image that misses its sun-altitude, off-nadir or saturation thresholds: `20241215_185916_33_4001`, `20250123_185507_64_4001`, `20250123_185518_92_4001`.
- The thumbnail is a locator map of the scene footprints, not imagery. `overview.tif` is the mosaic of the scenes' map images at 60 m Web Mercator pixels, and each item's `visual` is the scene at its 30 m ground pixel.
- The scenes are the ones Planet chose to release for this theme, not a survey of it. See the [catalog README](../README.md#known-limitations) for the limitations every collection shares.

## License and attribution

CC BY 4.0. Attribution: "Tanager STAC Data, available at www.planet.com/data/stac © [YEAR] Planet Labs PBC. All Rights Reserved", with [YEAR] the year of capture, prefaced with "Adapted from" for the Zarr stores. See the [catalog README](../README.md#license-and-attribution).

## Provenance

Produced by [Planet Labs PBC](https://www.planet.com), mirrored from Planet's [Fire STAC collection](https://www.planet.com/data/stac/tanager-core-imagery/fire/collection.json). The `updated` field of [collection.json](./collection.json) gives the time of the last sync. The Zarr stores are conversions of Planet's HDF5 files with unchanged values. See the [catalog README](../README.md#provenance) for the scripts.
