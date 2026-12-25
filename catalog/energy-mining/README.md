# Tanager-1 Energy and Mining

[Open in data browser](https://browser.portolan-sdi.org/#/external/data.source.coop/portolan-mirrors/planet-tanager-core-imagery/energy-mining/collection.json) · [Source repository](https://github.com/portolan-mirrors/planet-tanager-core-imagery) · [Report a problem](https://github.com/portolan-mirrors/planet-tanager-core-imagery/issues) · [Hosting repository](https://source.coop/portolan-mirrors/planet-tanager-core-imagery)

Basic (georeferenced, unprojected) and ortho (georeferenced, projected) core imagery data products from Tanager-1 for Energy and Mining applications. This collection mirrors Planet's [Energy and Mining](https://www.planet.com/data/stac/browser/tanager-core-imagery/energy-mining/collection.json) collection from its open [Tanager Core Imagery](https://www.planet.com/data/stac/browser/tanager-core-imagery/catalog.json) release. 

It holds 17 scenes acquired from 2024-09-25 to 2025-09-11. Planet describes the places as Nye County, Nevada, United States; Esmeralda County, Nevada, United States; Eddy County, New Mexico, United States; Jelanjska, Stanari Municipality, Republika Srpska, Bosnia and Herzegovina; Kutai Timur, East Kalimantan, Kalimantan, Indonesia; Vindhyanagar, Waidhan, Singrauli, Singrauli Tahsil, Singrauli, Madhya Pradesh, 486889, India; Ajo, Pima County, Arizona, 85321, United States; Turkkishlak, Ahangaran District, Tashkent Region, Uzbekistan; and 6 more. Planet also files some of them in other themes: 9 with [Tanager-1 Natural Lands](../natural-lands/README.md), 2 with [Tanager-1 Agriculture](../agriculture/README.md), 2 with [Tanager-1 Urban](../urban/README.md), 1 with [Tanager-1 Coastal and Water Bodies](../coastal-water-bodies/README.md). Their Zarr stores, 68 of them and 64.5 GB in total, live once under `data/`, and an item filed in two themes points at the same stores from both. Imaging modes ([defined in the agent guide](../AGENTS.md#imaging-modes)): 15 standard sensitivity, 2 maximum sensitivity.

## Scenes

| Scene id | Date | Place (Planet's description) | Quality | Mode | Cloud % |
|---|---|---|---|---|---|
| `20240925_185504_87_4001` | 2024-09-25 | Nye County, Nevada, United States | test | standard sensitivity | 2 |
| `20240925_185509_74_4001` | 2024-09-25 | Esmeralda County, Nevada, United States | test | standard sensitivity | 1 |
| `20250205_175845_00_4001` | 2025-02-05 | Eddy County, New Mexico, United States | standard | standard sensitivity | 0 |
| `20250221_102048_16_4001` | 2025-02-21 | Jelanjska, Stanari Municipality, Republika Srpska, Bosnia and Herzegovina | standard | standard sensitivity | 0 |
| `20250222_190233_00_4001` | 2025-02-22 | Nye County, Nevada, United States | standard | standard sensitivity | 0 |
| `20250222_190237_16_4001` | 2025-02-22 | Nye County, Nevada, United States | standard | standard sensitivity | 1 |
| `20250222_190241_32_4001` | 2025-02-22 | Esmeralda County, Nevada, United States | standard | standard sensitivity | 1 |
| `20250302_030003_92_4001` | 2025-03-02 | Kutai Timur, East Kalimantan, Kalimantan, Indonesia | standard | standard sensitivity | 2 |
| `20250305_053421_32_4001` | 2025-03-05 | Vindhyanagar, Waidhan, Singrauli, Singrauli Tahsil, Singrauli, Madhya Pradesh, 486889, India | standard | standard sensitivity | 2 |
| `20250501_185910_74_4001` | 2025-05-01 | Ajo, Pima County, Arizona, 85321, United States | standard | standard sensitivity | 1 |
| `20250503_064345_16_4001` | 2025-05-03 | Turkkishlak, Ahangaran District, Tashkent Region, Uzbekistan | standard | standard sensitivity | 0 |
| `20250504_030711_32_4001` | 2025-05-04 | Sepaso Barat, Kutai Timur, East Kalimantan, Kalimantan, Indonesia | standard | standard sensitivity | 0 |
| `20250516_181930_35_4001` | 2025-05-16 | Weld County, Colorado, United States | standard | standard sensitivity | 0 |
| `20250520_171055_87_4001` | 2025-05-20 | Unorganized North Cochrane, Cochrane District, Northeastern Ontario, Ontario, Canada | standard | standard sensitivity | 0 |
| `20250528_180922_74_4001` | 2025-05-28 | Midland County, Texas, United States | standard | standard sensitivity | 0 |
| `20250911_191523_58_4001` | 2025-09-11 | Salt Lake City, Salt Lake County, Utah, United States | standard | maximum sensitivity | 13 |
| `20250911_191547_88_4001` | 2025-09-11 | South Jordan, Salt Lake County, Utah, United States | standard | maximum sensitivity | 3 |

## Assets of each scene

Each item has a Zarr v3 store, converted by this mirror, for each HDF5 file Planet published: `ortho_sr_zarr`, `ortho_radiance_zarr`, `basic_sr_zarr` and `basic_radiance_zarr` (a scene without surface reflectance has only the two radiance stores), and Planet's own files linked in place: the visual RGB COG, the usable data masks, the geolocation array, the thumbnail and the original HDF5 files. It also has `visual`, a true-colour map image that this mirror renders from the reflectance (from Planet's visual COG for a scene without reflectance). The [catalog README](../README.md) describes the stores, and the [agent guide](AGENTS.md) has queries for this collection.

`items.parquet` indexes the items as [stac-geoparquet](https://github.com/stac-utils/stac-geoparquet), `footprints.pmtiles` draws the scene footprints in the data browser, and `footprints.parquet` holds the same polygons and attributes as GeoParquet.

## Quickstart

The examples need `pip install 'xarray>=2025.1' 'zarr>=3.1' fsspec aiohttp requests dask`. The spectrum at the centre pixel of scene `20240925_185504_87_4001`:

```python
import xarray as xr

ds = xr.open_zarr("https://data.source.coop/portolan-mirrors/planet-tanager-core-imagery/data/20240925_185504_87_4001/20240925_185504_87_4001_ortho_sr.zarr")
px = ds.surface_reflectance.sel(x=486615, y=4158255, method="nearest").compute()
print(px.sizes["wavelength"])
```

It prints `426`, one value per band. Values outside the scene's footprint are NaN.

A band map of the same scene from its 4x overview level (2x, 4x and 8x levels are in every store; the [catalog agent guide](../AGENTS.md#overviews) describes them):

```python
import xarray as xr

lv = xr.open_zarr("https://data.source.coop/portolan-mirrors/planet-tanager-core-imagery/data/20240925_185504_87_4001/20240925_185504_87_4001_ortho_sr.zarr", group="overview_4x")
band = lv.surface_reflectance.sel(wavelength=860, method="nearest").compute()
print(band.shape)
```

It prints `(235, 244)`, a quarter of the 938 by 973 full-resolution grid on each side.

## Known limitations

- 2 of the 17 scenes have Planet's `quality_category` `test`, which Planet gives an image that misses its sun-altitude, off-nadir or saturation thresholds: `20240925_185504_87_4001`, `20240925_185509_74_4001`.
- The thumbnail is a contact sheet of six scenes' centres, not a map of the collection. `overview.tif` is the mosaic of the scenes' map images at 120 m Web Mercator pixels, and each item's `visual` is the scene at its 30 m ground pixel.
- The scenes are the ones Planet chose to release for this theme, not a survey of it. See the [catalog README](../README.md#known-limitations) for the limitations every collection shares.

## License and attribution

CC BY 4.0. Attribution: "Tanager STAC Data, available at www.planet.com/data/stac © [YEAR] Planet Labs PBC. All Rights Reserved", with [YEAR] the year of capture, prefaced with "Adapted from" for the Zarr stores. See the [catalog README](../README.md#license-and-attribution).

## Provenance

Produced by [Planet Labs PBC](https://www.planet.com), mirrored from Planet's [Energy and Mining STAC collection](https://www.planet.com/data/stac/tanager-core-imagery/energy-mining/collection.json). The `updated` field of [collection.json](./collection.json) gives the time of the last sync. The Zarr stores are conversions of Planet's HDF5 files with unchanged values. See the [catalog README](../README.md#provenance) for the scripts.
