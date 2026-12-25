# Tanager-1 ROCX 2025

[Open in data browser](https://browser.portolan-sdi.org/#/external/data.source.coop/portolan-mirrors/planet-tanager-core-imagery/rocx2025/collection.json) · [Source repository](https://github.com/portolan-mirrors/planet-tanager-core-imagery) · [Report a problem](https://github.com/portolan-mirrors/planet-tanager-core-imagery/issues) · [Hosting repository](https://source.coop/portolan-mirrors/planet-tanager-core-imagery)

Basic (georeferenced, unprojected) and ortho (georeferenced, projected) core imagery data products from Tanager-1 for ROCX 2025 applications. This collection mirrors Planet's [ROCX 2025](https://www.planet.com/data/stac/browser/tanager-core-imagery/ROCX2025/collection.json) collection from its open [Tanager Core Imagery](https://www.planet.com/data/stac/browser/tanager-core-imagery/catalog.json) release. Planet's scene notes say each scene "covers the area of interest of the 2025 ROCX campaign led by Rochester Institute of Technology" ([ROCX 2025](https://www.rit.edu/dirs/ROCX2025)).

It holds 16 scenes acquired from 2025-07-04 to 2025-10-29. Planet describes the places as Monroe County, New York, United States; City of Rochester, Monroe County, New York, United States; Town of Rush, Monroe County, New York, 14543, United States; Town of Webster, Monroe County, New York, 14580, United States; Town of Pittsford, Monroe County, New York, 14534, United States; Town of Henrietta, Monroe County, New York, United States. Planet also files some of them in other themes: 9 with [Tanager-1 Urban](../urban/README.md), 7 with [Tanager-1 Coastal and Water Bodies](../coastal-water-bodies/README.md). Their Zarr stores, 64 of them and 68.0 GB in total, live once under `data/`, and an item filed in two themes points at the same stores from both. Imaging modes ([defined in the agent guide](../AGENTS.md#imaging-modes)): 16 standard sensitivity.

## Scenes

| Scene id | Date | Place (Planet's description) | Quality | Mode | Cloud % |
|---|---|---|---|---|---|
| `20250704_165204_61_4001` | 2025-07-04 | Monroe County, New York, United States | standard | standard sensitivity | 0 |
| `20250704_165208_78_4001` | 2025-07-04 | City of Rochester, Monroe County, New York, United States | standard | standard sensitivity | 1 |
| `20250704_165212_93_4001` | 2025-07-04 | Town of Rush, Monroe County, New York, 14543, United States | standard | standard sensitivity | 0 |
| `20250801_165544_61_4001` | 2025-08-01 | Monroe County, New York, United States | standard | standard sensitivity | 0 |
| `20250801_165548_86_4001` | 2025-08-01 | City of Rochester, Monroe County, New York, United States | standard | standard sensitivity | 4 |
| `20250801_165553_11_4001` | 2025-08-01 | Town of Rush, Monroe County, New York, 14543, United States | standard | standard sensitivity | 14 |
| `20250903_164714_08_4001` | 2025-09-03 | Town of Webster, Monroe County, New York, 14580, United States | standard | standard sensitivity | 1 |
| `20250903_164719_92_4001` | 2025-09-03 | Town of Webster, Monroe County, New York, 14580, United States | standard | standard sensitivity | 3 |
| `20250919_170233_04_4001` | 2025-09-19 | Town of Webster, Monroe County, New York, 14580, United States | standard | standard sensitivity | 0 |
| `20250919_170238_88_4001` | 2025-09-19 | Town of Pittsford, Monroe County, New York, 14534, United States | standard | standard sensitivity | 0 |
| `20251001_165049_07_4001` | 2025-10-01 | Town of Webster, Monroe County, New York, 14580, United States | standard | standard sensitivity | 1 |
| `20251001_165054_91_4001` | 2025-10-01 | Town of Pittsford, Monroe County, New York, 14534, United States | standard | standard sensitivity | 0 |
| `20251015_165255_92_4001` | 2025-10-15 | Monroe County, New York, United States | standard | standard sensitivity | 0 |
| `20251015_165301_89_4001` | 2025-10-15 | Town of Henrietta, Monroe County, New York, United States | standard | standard sensitivity | 5 |
| `20251029_165455_83_4001` | 2025-10-29 | Monroe County, New York, United States | standard | standard sensitivity | 0 |
| `20251029_165501_94_4001` | 2025-10-29 | Town of Henrietta, Monroe County, New York, United States | standard | standard sensitivity | 0 |

## Assets of each scene

Each item has a Zarr v3 store, converted by this mirror, for each HDF5 file Planet published: `ortho_sr_zarr`, `ortho_radiance_zarr`, `basic_sr_zarr` and `basic_radiance_zarr` (a scene without surface reflectance has only the two radiance stores), and Planet's own files linked in place: the visual RGB COG, the usable data masks, the geolocation array, the thumbnail and the original HDF5 files. It also has `visual`, a true-colour map image that this mirror renders from the reflectance (from Planet's visual COG for a scene without reflectance). The [catalog README](../README.md) describes the stores, and the [agent guide](AGENTS.md) has queries for this collection.

`items.parquet` indexes the items as [stac-geoparquet](https://github.com/stac-utils/stac-geoparquet), `footprints.pmtiles` draws the scene footprints in the data browser, and `footprints.parquet` holds the same polygons and attributes as GeoParquet.

## Quickstart

The examples need `pip install 'xarray>=2025.1' 'zarr>=3.1' fsspec aiohttp requests dask`. The spectrum at the centre pixel of scene `20250704_165204_61_4001`:

```python
import xarray as xr

ds = xr.open_zarr("https://data.source.coop/portolan-mirrors/planet-tanager-core-imagery/data/20250704_165204_61_4001/20250704_165204_61_4001_ortho_sr.zarr")
px = ds.surface_reflectance.sel(x=296265, y=4799115, method="nearest").compute()
print(px.sizes["wavelength"])
```

It prints `426`, one value per band. Values outside the scene's footprint are NaN.

A band map of the same scene from its 4x overview level (2x, 4x and 8x levels are in every store; the [catalog agent guide](../AGENTS.md#overviews) describes them):

```python
import xarray as xr

lv = xr.open_zarr("https://data.source.coop/portolan-mirrors/planet-tanager-core-imagery/data/20250704_165204_61_4001/20250704_165204_61_4001_ortho_sr.zarr", group="overview_4x")
band = lv.surface_reflectance.sel(wavelength=860, method="nearest").compute()
print(band.shape)
```

It prints `(187, 211)`, a quarter of the 746 by 842 full-resolution grid on each side.

## Known limitations

- The thumbnail is a locator map of the scene footprints, not imagery. `overview.tif` is the mosaic of the scenes' map images at 45 m Web Mercator pixels, and each item's `visual` is the scene at its 30 m ground pixel.
- The scenes are the ones Planet chose to release for this theme, not a survey of it. See the [catalog README](../README.md#known-limitations) for the limitations every collection shares.

## License and attribution

CC BY 4.0. Attribution: "Tanager STAC Data, available at www.planet.com/data/stac © [YEAR] Planet Labs PBC. All Rights Reserved", with [YEAR] the year of capture, prefaced with "Adapted from" for the Zarr stores. See the [catalog README](../README.md#license-and-attribution).

## Provenance

Produced by [Planet Labs PBC](https://www.planet.com), mirrored from Planet's [ROCX 2025 STAC collection](https://www.planet.com/data/stac/tanager-core-imagery/ROCX2025/collection.json). The `updated` field of [collection.json](./collection.json) gives the time of the last sync. The Zarr stores are conversions of Planet's HDF5 files with unchanged values. See the [catalog README](../README.md#provenance) for the scripts.
