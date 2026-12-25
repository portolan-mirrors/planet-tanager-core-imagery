# Tanager-1 Urban

[Open in data browser](https://browser.portolan-sdi.org/#/external/data.source.coop/portolan-mirrors/planet-tanager-core-imagery/urban/collection.json) · [Source repository](https://github.com/portolan-mirrors/planet-tanager-core-imagery) · [Report a problem](https://github.com/portolan-mirrors/planet-tanager-core-imagery/issues) · [Hosting repository](https://source.coop/portolan-mirrors/planet-tanager-core-imagery)

Basic (georeferenced, unprojected) and ortho (georeferenced, projected) core imagery data products from Tanager-1 for Urban applications. This collection mirrors Planet's [Urban](https://www.planet.com/data/stac/browser/tanager-core-imagery/urban/collection.json) collection from its open [Tanager Core Imagery](https://www.planet.com/data/stac/browser/tanager-core-imagery/catalog.json) release. 

It holds 58 scenes acquired from 2024-10-25 to 2025-10-29. Planet describes the places as Northridge, Northridge South Neighborhood Council District, Los Angeles, Los Angeles County, California, 91324, United States; Malibu, Los Angeles County, California, United States; Los Angeles County, California, United States; Primera Sección, Partido de Tigre, Buenos Aires, Argentina; Mitre, Villa Tesei, Partido de Hurlingham, Buenos Aires, Argentina; Colonia Usuluteca, Usulután, 3401, El Salvador; Puerta Maraven, Parroquia Cardón, Municipio Carirubana, Falcon State, 4154, Venezuela; Don Torcuato, Partido de Tigre, Buenos Aires, Argentina; and 36 more. Planet also files some of them in other themes: 14 with [Tanager-1 Natural Lands](../natural-lands/README.md), 12 with [Tanager-1 Agriculture](../agriculture/README.md), 10 with [Tanager-1 Coastal and Water Bodies](../coastal-water-bodies/README.md), 9 with [Tanager-1 ROCX 2025](../rocx2025/README.md), 2 with [Tanager-1 Energy and Mining](../energy-mining/README.md), 1 with [Tanager-1 GHGs and Other Gases](../ghg-plumes/README.md), 1 with [Tanager-1 Fire](../fire/README.md). Their Zarr stores, 230 of them and 215.5 GB in total, live once under `data/`, and an item filed in two themes points at the same stores from both. Imaging modes ([defined in the agent guide](../AGENTS.md#imaging-modes)): 44 standard sensitivity, 14 maximum sensitivity.

## Scenes

| Scene id | Date | Place (Planet's description) | Quality | Mode | Cloud % |
|---|---|---|---|---|---|
| `20241025_185051_28_4001` | 2024-10-25 | Northridge, Northridge South Neighborhood Council District, Los Angeles, Los Angeles County, California, 91324, United States | test | standard sensitivity | 1 |
| `20241025_185056_92_4001` | 2024-10-25 | Malibu, Los Angeles County, California, United States | test | standard sensitivity | 50 |
| `20241215_185902_00_4001` | 2024-12-15 | Los Angeles County, California, United States | test | maximum sensitivity | 0 |
| `20250213_142717_00_4001` | 2025-02-13 | Primera Sección, Partido de Tigre, Buenos Aires, Argentina | standard | maximum sensitivity | 0 |
| `20250213_142737_31_4001` | 2025-02-13 | Mitre, Villa Tesei, Partido de Hurlingham, Buenos Aires, Argentina | standard | maximum sensitivity | 1 |
| `20250223_165542_16_4001` | 2025-02-23 | Colonia Usuluteca, Usulután, 3401, El Salvador | standard | standard sensitivity | 0 |
| `20250225_153627_16_4001` | 2025-02-25 | Puerta Maraven, Parroquia Cardón, Municipio Carirubana, Falcon State, 4154, Venezuela | standard | standard sensitivity | 0 |
| `20250313_143015_00_4001` | 2025-03-13 | Primera Sección, Partido de Tigre, Buenos Aires, Argentina | standard | maximum sensitivity | 6 |
| `20250313_143031_92_4001` | 2025-03-13 | Don Torcuato, Partido de Tigre, Buenos Aires, Argentina | standard | maximum sensitivity | 1 |
| `20250313_143048_81_4001` | 2025-03-13 | Castelar, Partido de Morón, Buenos Aires, Argentina | standard | maximum sensitivity | 1 |
| `20250407_035451_00_4001` | 2025-04-07 | Khu phố 22, Phường Hiệp Bình, Thủ Đức, Ho Chi Minh City, Vietnam | standard | maximum sensitivity | 0 |
| `20250407_035509_25_4001` | 2025-04-07 | Xã Bình Hưng, Ho Chi Minh City, Vietnam | standard | maximum sensitivity | 1 |
| `20250407_192247_40_4001` | 2025-04-07 | Unincorporated Santa Monica Mountains, Los Angeles County, California, United States | standard | standard sensitivity | 0 |
| `20250412_111800_00_4001` | 2025-04-12 | East, Groningen, Netherlands | standard | standard sensitivity | 0 |
| `20250412_111804_16_4001` | 2025-04-12 | Donderen, Tynaarlo, Drenthe, Netherlands | standard | standard sensitivity | 0 |
| `20250412_111808_32_4001` | 2025-04-12 | Smilde, Midden-Drenthe, Drenthe, Netherlands | standard | standard sensitivity | 0 |
| `20250423_193451_57_4001` | 2025-04-23 | Portland, Multnomah County, Oregon, United States | standard | standard sensitivity | 1 |
| `20250426_111955_00_4001` | 2025-04-26 | Almere Buiten, Almere, Flevoland, Netherlands, 1335 GR, Netherlands | standard | standard sensitivity | 1 |
| `20250426_111959_16_4001` | 2025-04-26 | Eemnes, Utrecht, Netherlands | standard | standard sensitivity | 1 |
| `20250426_112003_32_4001` | 2025-04-26 | De Bilt, Utrecht, Netherlands | standard | standard sensitivity | 1 |
| `20250503_020525_16_4001` | 2025-05-03 | Hekinan, Aichi Prefecture, 447-0027, Japan | standard | standard sensitivity | 0 |
| `20250503_112042_00_4001` | 2025-05-03 | Almere Buiten, Almere, Flevoland, Netherlands, 1335 GR, Netherlands | standard | standard sensitivity | 3 |
| `20250503_112046_16_4001` | 2025-05-03 | Eemnes, Utrecht, Netherlands | standard | standard sensitivity | 1 |
| `20250503_112050_32_4001` | 2025-05-03 | De Bilt, Utrecht, Netherlands | standard | standard sensitivity | 0 |
| `20250514_193937_64_4001` | 2025-05-14 | Albany, Alameda County, California, United States | standard | standard sensitivity | 1 |
| `20250515_080954_16_4001` | 2025-05-15 | As Sali Municipality, Riyadh governorate, Riyadh Region, Saudi Arabia | standard | standard sensitivity | 74 |
| `20250516_164837_16_4001` | 2025-05-16 | Jacksonville, Duval County, Florida, United States | standard | standard sensitivity | 3 |
| `20250606_152952_74_4001` | 2025-06-06 | Milluni Bajo, El Alto, Pedro Domingo Murillo, La Paz, Bolivia | standard | standard sensitivity | 0 |
| `20250626_144415_59_4001` | 2025-06-26 | Primera Sección, Partido de Tigre, Buenos Aires, Argentina | standard | standard sensitivity | 0 |
| `20250626_144419_75_4001` | 2025-06-26 | Campo de Mayo, Partido de San Miguel, Buenos Aires, 1659, Argentina | standard | standard sensitivity | 1 |
| `20250626_144423_91_4001` | 2025-06-26 | Castelar, Partido de Morón, Buenos Aires, Argentina | standard | standard sensitivity | 0 |
| `20250703_063928_86_4001` | 2025-07-03 | Kurgancha, Baliqchi District, Andijan Region, 170300, Uzbekistan | standard | standard sensitivity | 1 |
| `20250704_165208_78_4001` | 2025-07-04 | City of Rochester, Monroe County, New York, United States | standard | standard sensitivity | 1 |
| `20250704_165212_93_4001` | 2025-07-04 | Town of Rush, Monroe County, New York, 14543, United States | standard | standard sensitivity | 0 |
| `20250712_100036_58_4001` | 2025-07-12 | Ντεπώ, 5th District of Thessaloniki, Thessaloniki Municipal Unit, Municipality of Thessaloniki, Thessaloniki Regional Unit, Central Macedonia, Macedonia and Thrace, 546 46, Greece | standard | standard sensitivity | 2 |
| `20250712_100040_74_4001` | 2025-07-12 | Επανομή, Thermaikos Municipality, Thessaloniki Regional Unit, Central Macedonia, Macedonia and Thrace, 575 00, Greece | standard | standard sensitivity | 0 |
| `20250724_144826_58_4001` | 2025-07-24 | Primera Sección, Partido de Tigre, Buenos Aires, Argentina | standard | standard sensitivity | 0 |
| `20250724_144830_83_4001` | 2025-07-24 | Don Torcuato, Partido de Tigre, Buenos Aires, Argentina | standard | standard sensitivity | 5 |
| `20250724_144835_07_4001` | 2025-07-24 | Castelar, Partido de Morón, Buenos Aires, Argentina | standard | standard sensitivity | 1 |
| `20250726_192343_21_4001` | 2025-07-26 | Valencia, Los Angeles County, California, 91383, United States | standard | maximum sensitivity | 1 |
| `20250726_192403_06_4001` | 2025-07-26 | Simi Valley, Ventura County, California, United States | standard | maximum sensitivity | 2 |
| `20250801_165548_86_4001` | 2025-08-01 | City of Rochester, Monroe County, New York, United States | standard | standard sensitivity | 4 |
| `20250801_165553_11_4001` | 2025-08-01 | Town of Rush, Monroe County, New York, 14543, United States | standard | standard sensitivity | 14 |
| `20250806_164239_82_4001` | 2025-08-06 | Knoxdale-Merivale, Nepean, Ottawa, Eastern Ontario, Ontario, Canada | standard | standard sensitivity | 0 |
| `20250824_171853_67_4001` | 2025-08-24 | Fraternidad Antorchista, Othón P. Blanco, Quintana Roo, 77029, Mexico | standard | standard sensitivity | 7 |
| `20250903_164719_92_4001` | 2025-09-03 | Town of Webster, Monroe County, New York, 14580, United States | standard | standard sensitivity | 3 |
| `20250911_191523_58_4001` | 2025-09-11 | Salt Lake City, Salt Lake County, Utah, United States | standard | maximum sensitivity | 13 |
| `20250911_191547_88_4001` | 2025-09-11 | South Jordan, Salt Lake County, Utah, United States | standard | maximum sensitivity | 3 |
| `20250914_171527_18_4001` | 2025-09-14 | Melvindale, Wayne County, Michigan, 48122, United States | standard | maximum sensitivity | 1 |
| `20250916_144245_51_4001` | 2025-09-16 | Campo de Mayo, Partido de San Miguel, Buenos Aires, 1659, Argentina | standard | standard sensitivity | 3 |
| `20250916_144249_76_4001` | 2025-09-16 | Libertad, Partido de Merlo, Buenos Aires, 1716, Argentina | standard | standard sensitivity | 0 |
| `20250916_144254_01_4001` | 2025-09-16 | Virrey Del Pino, Partido de La Matanza, Buenos Aires, Argentina | standard | standard sensitivity | 0 |
| `20250918_112731_80_4001` | 2025-09-18 | Serémange-Erzange, Thionville, Moselle, Grand Est, Metropolitan France, 57290, France | standard | standard sensitivity | 0 |
| `20250919_170238_88_4001` | 2025-09-19 | Town of Pittsford, Monroe County, New York, 14534, United States | standard | standard sensitivity | 0 |
| `20250920_193148_33_4001` | 2025-09-20 | Warner Center, Woodland Hills-Warner Center Neighborhood Council District, Los Angeles, Los Angeles County, California, 91367, United States | standard | maximum sensitivity | 3 |
| `20251001_165054_91_4001` | 2025-10-01 | Town of Pittsford, Monroe County, New York, 14534, United States | standard | standard sensitivity | 0 |
| `20251015_165301_89_4001` | 2025-10-15 | Town of Henrietta, Monroe County, New York, United States | standard | standard sensitivity | 5 |
| `20251029_165501_94_4001` | 2025-10-29 | Town of Henrietta, Monroe County, New York, United States | standard | standard sensitivity | 0 |

## Assets of each scene

Each item has a Zarr v3 store, converted by this mirror, for each HDF5 file Planet published: `ortho_sr_zarr`, `ortho_radiance_zarr`, `basic_sr_zarr` and `basic_radiance_zarr` (a scene without surface reflectance has only the two radiance stores), and Planet's own files linked in place: the visual RGB COG, the usable data masks, the geolocation array, the thumbnail and the original HDF5 files. It also has `visual`, a true-colour map image that this mirror renders from the reflectance (from Planet's visual COG for a scene without reflectance). The [catalog README](../README.md) describes the stores, and the [agent guide](AGENTS.md) has queries for this collection.

`items.parquet` indexes the items as [stac-geoparquet](https://github.com/stac-utils/stac-geoparquet), `footprints.pmtiles` draws the scene footprints in the data browser, and `footprints.parquet` holds the same polygons and attributes as GeoParquet.

## Quickstart

The examples need `pip install 'xarray>=2025.1' 'zarr>=3.1' fsspec aiohttp requests dask`. The spectrum at the centre pixel of scene `20241025_185051_28_4001`:

```python
import xarray as xr

ds = xr.open_zarr("https://data.source.coop/portolan-mirrors/planet-tanager-core-imagery/data/20241025_185051_28_4001/20241025_185051_28_4001_ortho_sr.zarr")
px = ds.surface_reflectance.sel(x=358275, y=3789645, method="nearest").compute()
print(px.sizes["wavelength"])
```

It prints `426`, one value per band. Values outside the scene's footprint are NaN.

A band map of the same scene from its 4x overview level (2x, 4x and 8x levels are in every store; the [catalog agent guide](../AGENTS.md#overviews) describes them):

```python
import xarray as xr

lv = xr.open_zarr("https://data.source.coop/portolan-mirrors/planet-tanager-core-imagery/data/20241025_185051_28_4001/20241025_185051_28_4001_ortho_sr.zarr", group="overview_4x")
band = lv.surface_reflectance.sel(wavelength=860, method="nearest").compute()
print(band.shape)
```

It prints `(267, 242)`, a quarter of the 1066 by 966 full-resolution grid on each side.

## Known limitations

- 3 of the 58 scenes have Planet's `quality_category` `test`, which Planet gives an image that misses its sun-altitude, off-nadir or saturation thresholds: `20241025_185051_28_4001`, `20241025_185056_92_4001`, `20241215_185902_00_4001`.
- Planet published no surface reflectance for `20250606_152952_74_4001`; only the radiance stores exist for it.
- The thumbnail is a contact sheet of six scenes' centres, not a map of the collection. `overview.tif` is the mosaic of the scenes' map images at 120 m Web Mercator pixels, and each item's `visual` is the scene at its 30 m ground pixel.
- The scenes are the ones Planet chose to release for this theme, not a survey of it. See the [catalog README](../README.md#known-limitations) for the limitations every collection shares.

## License and attribution

CC BY 4.0. Attribution: "Tanager STAC Data, available at www.planet.com/data/stac © [YEAR] Planet Labs PBC. All Rights Reserved", with [YEAR] the year of capture, prefaced with "Adapted from" for the Zarr stores. See the [catalog README](../README.md#license-and-attribution).

## Provenance

Produced by [Planet Labs PBC](https://www.planet.com), mirrored from Planet's [Urban STAC collection](https://www.planet.com/data/stac/tanager-core-imagery/urban/collection.json). The `updated` field of [collection.json](./collection.json) gives the time of the last sync. The Zarr stores are conversions of Planet's HDF5 files with unchanged values. See the [catalog README](../README.md#provenance) for the scripts.
