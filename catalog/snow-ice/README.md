# Tanager-1 Snow and Ice

[Open in data browser](https://browser.portolan-sdi.org/#/external/data.source.coop/portolan-mirrors/planet-tanager-core-imagery/snow-ice/collection.json) · [Source repository](https://github.com/portolan-mirrors/planet-tanager-core-imagery) · [Report a problem](https://github.com/portolan-mirrors/planet-tanager-core-imagery/issues) · [Hosting repository](https://source.coop/portolan-mirrors/planet-tanager-core-imagery)

Basic (georeferenced, unprojected) and ortho (georeferenced, projected) core imagery data products from Tanager-1 for Snow and Ice applications. This collection mirrors Planet's [Snow and Ice](https://www.planet.com/data/stac/browser/tanager-core-imagery/snow-ice/collection.json) collection from its open [Tanager Core Imagery](https://www.planet.com/data/stac/browser/tanager-core-imagery/catalog.json) release. 

It holds 7 scenes acquired from 2025-04-11 to 2025-06-06. Planet also files some of them in other themes: 5 with [Tanager-1 Coastal and Water Bodies](../coastal-water-bodies/README.md), 2 with [Tanager-1 Natural Lands](../natural-lands/README.md). Their Zarr stores, 28 of them and 25.2 GB in total, live once under `data/`, and an item filed in two themes points at the same stores from both. Imaging modes: 7 standard sensitivity.

## Scenes

| Scene id | Date | Place (Planet's description) | Quality | Mode | Cloud % |
|---|---|---|---|---|---|
| `20250411_163421_16_4001` | 2025-04-11 | Qikiqtaaluk Region, Nunavut, Canada | standard | standard sensitivity | 17 |
| `20250419_173128_87_4001` | 2025-04-19 | Qikiqtaaluk Region, Nunavut, Canada | standard | standard sensitivity | 0 |
| `20250511_011730_87_4001` | 2025-05-11 | Bilibinsky District, Chukotka Autonomous Okrug, Far Eastern Federal District, Russia | standard | standard sensitivity | 2 |
| `20250514_223907_74_4001` | 2025-05-14 | Unorganized Borough, Alaska, United States | standard | standard sensitivity | 0 |
| `20250515_202305_00_4001` | 2025-05-15 | Inuvialuit Settlement Region, Inuvik Region, Northwest Territories, Canada | standard | standard sensitivity | 7 |
| `20250516_132954_74_4001` | 2025-05-16 | Offshore Greenland | standard | standard sensitivity | 0 |
| `20250606_181248_58_4001` | 2025-06-06 | Sirmilik National Park, Qikiqtaaluk Region, Nunavut, Canada | standard | standard sensitivity | 11 |

## Assets of each scene

Each item has a Zarr v3 store, converted by this mirror, for each HDF5 file Planet published: `ortho_sr_zarr`, `ortho_radiance_zarr`, `basic_sr_zarr` and `basic_radiance_zarr` (a scene without surface reflectance has only the two radiance stores), and Planet's own files linked in place: the visual RGB COG, the usable data masks, the geolocation array, the thumbnail and the original HDF5 files. The [catalog README](../README.md) describes the stores, and the [agent guide](AGENTS.md) has queries for this collection.

`items.parquet` indexes the items as [stac-geoparquet](https://github.com/stac-utils/stac-geoparquet), and `footprints.pmtiles` draws the scene footprints in the data browser.

## Quickstart

The spectrum at the centre pixel of scene `20250411_163421_16_4001`:

```python
import xarray as xr

ds = xr.open_zarr("https://data.source.coop/portolan-mirrors/planet-tanager-core-imagery/data/20250411_163421_16_4001/20250411_163421_16_4001_ortho_sr.zarr")
px = ds.surface_reflectance.sel(x=590595, y=7360065, method="nearest")
print(px.sizes, float(px.max()))
```

## License and attribution

CC BY 4.0. Attribution: "Tanager STAC Data, available at www.planet.com/data/stac © [YEAR] Planet Labs PBC. All Rights Reserved", with [YEAR] the year of capture, prefaced with "Adapted from" for the Zarr stores. See the [catalog README](../README.md#license-and-attribution).

## Provenance

Produced by [Planet Labs PBC](https://www.planet.com), mirrored from Planet's [Snow and Ice STAC collection](https://www.planet.com/data/stac/tanager-core-imagery/snow-ice/collection.json). The `updated` field of [collection.json](./collection.json) gives the time of the last sync. The Zarr stores are conversions of Planet's HDF5 files with unchanged values. See the [catalog README](../README.md#provenance) for the scripts.
