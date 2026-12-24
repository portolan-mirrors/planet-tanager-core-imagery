# Tanager-1 GHGs and Other Gases

[Open in data browser](https://browser.portolan-sdi.org/#/external/data.source.coop/portolan-mirrors/planet-tanager-core-imagery/ghg-plumes/collection.json) · [Source repository](https://github.com/portolan-mirrors/planet-tanager-core-imagery) · [Report a problem](https://github.com/portolan-mirrors/planet-tanager-core-imagery/issues) · [Hosting repository](https://source.coop/portolan-mirrors/planet-tanager-core-imagery)

Basic (georeferenced, unprojected) and ortho (georeferenced, projected) core imagery data products from Tanager-1 for GHGs and Other Gases applications. This collection mirrors Planet's [GHGs and Other Gases](https://www.planet.com/data/stac/browser/tanager-core-imagery/GHG-plumes/collection.json) collection from its open [Tanager Core Imagery](https://www.planet.com/data/stac/browser/tanager-core-imagery/catalog.json) release. Planet's scene notes in this collection mention methane plumes, a controlled-release plume ("Controlled release plume example"), potential ammonia plumes ("Potential NH3 plume detected") and a carbon dioxide plume ("there is a CO2 plume present in this collect"). Only scenes filed in this collection have Planet's methane quicklook (`ortho_ql_ch4`), plume features (`ql_ch4_json`) and a PlanetScope reference mosaic (`recent_monthly_mosaic`).

It holds 8 scenes acquired from 2024-10-04 to 2025-07-03. Planet also files some of them in other themes: 1 with [Tanager-1 Agriculture](../agriculture/README.md), 1 with [Tanager-1 Urban](../urban/README.md). Their Zarr stores, 30 of them and 36.4 GB in total, live once under `data/`, and an item filed in two themes points at the same stores from both. Imaging modes: 5 standard sensitivity, 2 glint, 1 maximum sensitivity.

## Scenes

| Scene id | Date | Place (Planet's description) | Quality | Mode | Cloud % |
|---|---|---|---|---|---|
| `20241004_081921_28_4001` | 2024-10-04 | As-Sa'duni, Khasham Subdistrict, Deir ez-Zor District, Deir ez-Zor Governorate, Syria | test | standard sensitivity | 0 |
| `20241121_183741_33_4001` | 2024-11-21 | Casa Grande, Pinal County, Arizona, United States | test | maximum sensitivity | 0 |
| `20250114_062056_92_4001` | 2025-01-14 | Ghazi, Rojhan Tehsil, Rajanpur District, Dera Ghazi Khan Division, Punjab, Pakistan | test | standard sensitivity | 0 |
| `20250219_053251_31_4001` | 2025-02-19 | Kusmunda, Katghora Tahsil, Korba, Chhattisgarh, 495454, India | standard | standard sensitivity | 0 |
| `20250226_065447_19_4001` | 2025-02-26 | Purovsky Rayon, Yamalo-Nenets Autonomous Okrug, Ural Federal District, Russia | standard | standard sensitivity | 74 |
| `20250423_134021_00_4001` | 2025-04-23 | Brazil Offshore | standard | glint | 14 |
| `20250423_134026_31_4001` | 2025-04-23 | Brazil Offshore | standard | glint | 9 |
| `20250703_063928_86_4001` | 2025-07-03 | Kurgancha, Baliqchi District, Andijan Region, 170300, Uzbekistan | standard | standard sensitivity | 1 |

## Assets of each scene

Each item has a Zarr v3 store, converted by this mirror, for each HDF5 file Planet published: `ortho_sr_zarr`, `ortho_radiance_zarr`, `basic_sr_zarr` and `basic_radiance_zarr` (a scene without surface reflectance has only the two radiance stores), and Planet's own files linked in place: the visual RGB COG, the usable data masks, the geolocation array, the thumbnail and the original HDF5 files. The [catalog README](../README.md) describes the stores, and the [agent guide](AGENTS.md) has queries for this collection.

`items.parquet` indexes the items as [stac-geoparquet](https://github.com/stac-utils/stac-geoparquet), and `footprints.pmtiles` draws the scene footprints in the data browser.

## Quickstart

The spectrum at the centre pixel of scene `20241004_081921_28_4001`:

```python
import xarray as xr

ds = xr.open_zarr("https://data.source.coop/portolan-mirrors/planet-tanager-core-imagery/data/20241004_081921_28_4001/20241004_081921_28_4001_ortho_sr.zarr")
px = ds.surface_reflectance.sel(x=623295, y=3906405, method="nearest")
print(px.sizes, float(px.max()))
```

## License and attribution

CC BY 4.0. Attribution: "Tanager STAC Data, available at www.planet.com/data/stac © [YEAR] Planet Labs PBC. All Rights Reserved", with [YEAR] the year of capture, prefaced with "Adapted from" for the Zarr stores. See the [catalog README](../README.md#license-and-attribution).

## Provenance

Produced by [Planet Labs PBC](https://www.planet.com), mirrored from Planet's [GHGs and Other Gases STAC collection](https://www.planet.com/data/stac/tanager-core-imagery/GHG-plumes/collection.json). The `updated` field of [collection.json](./collection.json) gives the time of the last sync. The Zarr stores are conversions of Planet's HDF5 files with unchanged values. See the [catalog README](../README.md#provenance) for the scripts.
