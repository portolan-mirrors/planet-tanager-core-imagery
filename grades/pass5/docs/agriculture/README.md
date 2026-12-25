# Tanager-1 Agriculture

[Open in data browser](https://browser.portolan-sdi.org/#/external/data.source.coop/portolan-mirrors/planet-tanager-core-imagery/agriculture/collection.json) · [Source repository](https://github.com/portolan-mirrors/planet-tanager-core-imagery) · [Report a problem](https://github.com/portolan-mirrors/planet-tanager-core-imagery/issues) · [Hosting repository](https://source.coop/portolan-mirrors/planet-tanager-core-imagery)

Basic (georeferenced, unprojected) and ortho (georeferenced, projected) core imagery data products from Tanager-1 for Agriculture applications. This collection mirrors Planet's [Agriculture](https://www.planet.com/data/stac/browser/tanager-core-imagery/agriculture/collection.json) collection from its open [Tanager Core Imagery](https://www.planet.com/data/stac/browser/tanager-core-imagery/catalog.json) release. 

It holds 44 scenes acquired from 2025-01-14 to 2025-09-29. Planet describes the places as Ghazi, Rojhan Tehsil, Rajanpur District, Dera Ghazi Khan Division, Punjab, Pakistan; Jucuapa, Usulután, El Salvador; Colonia Usuluteca, Usulután, 3401, El Salvador; El Algarrobal, Municipio de Profesor Salvador Mazza, General San Martín, Salta, Argentina; Mariscal Estigarribia, Boquerón, Región Occidental, 160201, Paraguay; Vagra Taluka, Bharuch, Gujarat, India; Ghatampur, Kanpur Nagar, Uttar Pradesh, India; La Puebla de los Infantes, Sevilla, Andalusia, Spain; and 32 more. Planet also files some of them in other themes: 18 with [Tanager-1 Natural Lands](../natural-lands/README.md), 12 with [Tanager-1 Urban](../urban/README.md), 7 with [Tanager-1 Coastal and Water Bodies](../coastal-water-bodies/README.md), 2 with [Tanager-1 Energy and Mining](../energy-mining/README.md), 1 with [Tanager-1 GHGs and Other Gases](../ghg-plumes/README.md). Their Zarr stores, 176 of them and 155.5 GB in total, live once under `data/`, and an item filed in two themes points at the same stores from both. Imaging modes ([defined in the agent guide](../AGENTS.md#imaging-modes)): 41 standard sensitivity, 3 maximum sensitivity.

## Scenes

| Scene id | Date | Place (Planet's description) | Quality | Mode | Cloud % |
|---|---|---|---|---|---|
| `20250114_062056_92_4001` | 2025-01-14 | Ghazi, Rojhan Tehsil, Rajanpur District, Dera Ghazi Khan Division, Punjab, Pakistan | test | standard sensitivity | 0 |
| `20250223_165538_00_4001` | 2025-02-23 | Jucuapa, Usulután, El Salvador | standard | standard sensitivity | 0 |
| `20250223_165542_16_4001` | 2025-02-23 | Colonia Usuluteca, Usulután, 3401, El Salvador | standard | standard sensitivity | 0 |
| `20250224_145149_32_4001` | 2025-02-24 | El Algarrobal, Municipio de Profesor Salvador Mazza, General San Martín, Salta, Argentina | standard | standard sensitivity | 0 |
| `20250301_143913_32_4001` | 2025-03-01 | Mariscal Estigarribia, Boquerón, Región Occidental, 160201, Paraguay | standard | standard sensitivity | 1 |
| `20250311_061550_53_4001` | 2025-03-11 | Vagra Taluka, Bharuch, Gujarat, India | standard | standard sensitivity | 0 |
| `20250321_054913_40_4001` | 2025-03-21 | Ghatampur, Kanpur Nagar, Uttar Pradesh, India | standard | standard sensitivity | 0 |
| `20250331_113403_16_4001` | 2025-03-31 | La Puebla de los Infantes, Sevilla, Andalusia, Spain | standard | standard sensitivity | 0 |
| `20250407_035509_25_4001` | 2025-04-07 | Xã Bình Hưng, Ho Chi Minh City, Vietnam | standard | maximum sensitivity | 1 |
| `20250407_035527_47_4001` | 2025-04-07 | Tân Lân, Xã Tân Lân, Tây Ninh Province, Vietnam | standard | maximum sensitivity | 0 |
| `20250412_111800_00_4001` | 2025-04-12 | East, Groningen, Netherlands | standard | standard sensitivity | 0 |
| `20250412_111804_16_4001` | 2025-04-12 | Donderen, Tynaarlo, Drenthe, Netherlands | standard | standard sensitivity | 0 |
| `20250412_111808_32_4001` | 2025-04-12 | Smilde, Midden-Drenthe, Drenthe, Netherlands | standard | standard sensitivity | 0 |
| `20250426_111955_00_4001` | 2025-04-26 | Almere Buiten, Almere, Flevoland, Netherlands, 1335 GR, Netherlands | standard | standard sensitivity | 1 |
| `20250426_111959_16_4001` | 2025-04-26 | Eemnes, Utrecht, Netherlands | standard | standard sensitivity | 1 |
| `20250426_112003_32_4001` | 2025-04-26 | De Bilt, Utrecht, Netherlands | standard | standard sensitivity | 1 |
| `20250430_101724_87_4001` | 2025-04-30 | Massafra, Taranto, Apulia, 74016, Italy | standard | standard sensitivity | 2 |
| `20250501_143138_87_4001` | 2025-05-01 | Campo Verde, Região Geográfica Imediata de Cuiabá, Região Metropolitana do Vale do Rio Cuiabá, Região Geográfica Intermediária de Cuiabá, Mato Grosso, Central-West Region, 78840-000, Brazil | standard | standard sensitivity | 0 |
| `20250503_112042_00_4001` | 2025-05-03 | Almere Buiten, Almere, Flevoland, Netherlands, 1335 GR, Netherlands | standard | standard sensitivity | 3 |
| `20250503_112046_16_4001` | 2025-05-03 | Eemnes, Utrecht, Netherlands | standard | standard sensitivity | 1 |
| `20250503_112050_32_4001` | 2025-05-03 | De Bilt, Utrecht, Netherlands | standard | standard sensitivity | 0 |
| `20250504_030711_32_4001` | 2025-05-04 | Sepaso Barat, Kutai Timur, East Kalimantan, Kalimantan, Indonesia | standard | standard sensitivity | 0 |
| `20250504_092952_87_4001` | 2025-05-04 | Hex Park, Breede Valley Ward 10, Worcester, Breede Valley Local Municipality, Cape Winelands District Municipality, Western Cape, 6849, South Africa | standard | standard sensitivity | 0 |
| `20250506_044922_74_4001` | 2025-05-06 | Yae Lel Thit, Kamma Township, Thayet District, Magway, Myanmar | standard | standard sensitivity | 0 |
| `20250510_005001_00_4001` | 2025-05-10 | Pilliga, Narrabri Shire Council, New South Wales, 2388, Australia | standard | standard sensitivity | 0 |
| `20250510_112042_16_4001` | 2025-05-10 | Ringkøbing-Skjern Municipality, Central Denmark Region, Denmark | standard | standard sensitivity | 0 |
| `20250514_115302_15_4001` | 2025-05-14 | Cantillana, Sevilla, Andalusia, Spain | standard | standard sensitivity | 0 |
| `20250516_121248_87_4001` | 2025-05-16 | Kahi, Communauté rurale de Kahi, Arrondissement de Gniby, Département de Kaffrine, Kaffrine Region, Senegal | standard | standard sensitivity | 0 |
| `20250516_181930_35_4001` | 2025-05-16 | Weld County, Colorado, United States | standard | standard sensitivity | 0 |
| `20250521_194038_10_4001` | 2025-05-21 | Solano County, California, United States | standard | standard sensitivity | 0 |
| `20250606_085958_90_4001` | 2025-06-06 | Раздольненское сельское поселение, Kushchovsky District, Krasnodar Krai, 352019, Russia | standard | standard sensitivity | 0 |
| `20250606_103541_58_4001` | 2025-06-06 | Pianoneve, Buseto Palizzolo, Trapani, Sicily, 91012, Italy | standard | standard sensitivity | 0 |
| `20250608_091605_90_4001` | 2025-06-08 | Çumra, Konya, Central Anatolia Region, 42500, Turkey | standard | standard sensitivity | 2 |
| `20250729_185845_51_4001` | 2025-07-29 | Heroica Caborca, Caborca, Sonora, 83600, Mexico | standard | standard sensitivity | 8 |
| `20250729_185850_46_4001` | 2025-07-29 | Caborca, Sonora, Mexico | standard | standard sensitivity | 2 |
| `20250806_164245_93_4001` | 2025-08-06 | Rideau-Jock, Ottawa, Eastern Ontario, Ontario, Canada | standard | standard sensitivity | 0 |
| `20250812_110905_82_4001` | 2025-08-12 | Kleingartach, Eppingen, Verwaltungsgemeinschaft Eppingen, Landkreis Heilbronn, Baden-Württemberg, Germany | standard | standard sensitivity | 0 |
| `20250827_091448_68_4001` | 2025-08-27 | Kafue District, Lusaka Province, Zambia | standard | standard sensitivity | 0 |
| `20250827_091457_00_4001` | 2025-08-27 | Lubombo, Mazabuka District, Southern Province, Zambia | standard | standard sensitivity | 0 |
| `20250914_171551_87_4001` | 2025-09-14 | South Rockwood, Monroe County, Michigan, United States | standard | maximum sensitivity | 1 |
| `20250916_144254_01_4001` | 2025-09-16 | Virrey Del Pino, Partido de La Matanza, Buenos Aires, Argentina | standard | standard sensitivity | 0 |
| `20250918_112737_91_4001` | 2025-09-18 | Rezonville, Rezonville-Vionville, Metz, Moselle, Grand Est, Metropolitan France, 57130, France | standard | standard sensitivity | 0 |
| `20250929_085917_91_4001` | 2025-09-29 | Horo Guduru, Oromia Region, Ethiopia | standard | standard sensitivity | 0 |
| `20250929_085922_06_4001` | 2025-09-29 | Horo Guduru, Oromia Region, Ethiopia | standard | standard sensitivity | 1 |

## Assets of each scene

Each item has a Zarr v3 store, converted by this mirror, for each HDF5 file Planet published: `ortho_sr_zarr`, `ortho_radiance_zarr`, `basic_sr_zarr` and `basic_radiance_zarr` (a scene without surface reflectance has only the two radiance stores), and Planet's own files linked in place: the visual RGB COG, the usable data masks, the geolocation array, the thumbnail and the original HDF5 files. It also has `visual`, a true-colour map image that this mirror renders from the reflectance (from Planet's visual COG for a scene without reflectance). The [catalog README](../README.md) describes the stores, and the [agent guide](AGENTS.md) has queries for this collection.

`items.parquet` indexes the items as [stac-geoparquet](https://github.com/stac-utils/stac-geoparquet), `footprints.pmtiles` draws the scene footprints in the data browser, and `footprints.parquet` holds the same polygons and attributes as GeoParquet.

## Quickstart

The examples need `pip install 'xarray>=2025.1' 'zarr>=3.1' fsspec aiohttp requests dask`. The spectrum at the centre pixel of scene `20250114_062056_92_4001`:

```python
import xarray as xr

ds = xr.open_zarr("https://data.source.coop/portolan-mirrors/planet-tanager-core-imagery/data/20250114_062056_92_4001/20250114_062056_92_4001_ortho_sr.zarr")
px = ds.surface_reflectance.sel(x=572115, y=3099795, method="nearest").compute()
print(px.sizes["wavelength"])
```

It prints `426`, one value per band. Values outside the scene's footprint are NaN.

A band map of the same scene from its 4x overview level (2x, 4x and 8x levels are in every store; the [catalog agent guide](../AGENTS.md#overviews) describes them):

```python
import xarray as xr

lv = xr.open_zarr("https://data.source.coop/portolan-mirrors/planet-tanager-core-imagery/data/20250114_062056_92_4001/20250114_062056_92_4001_ortho_sr.zarr", group="overview_4x")
band = lv.surface_reflectance.sel(wavelength=860, method="nearest").compute()
print(band.shape)
```

It prints `(257, 212)`, a quarter of the 1025 by 846 full-resolution grid on each side.

## Known limitations

- 1 of the 44 scenes has Planet's `quality_category` `test`, which Planet gives an image that misses its sun-altitude, off-nadir or saturation thresholds: `20250114_062056_92_4001`.
- The thumbnail is a contact sheet of six scenes' centres, not a map of the collection. `overview.tif` is the mosaic of the scenes' map images at 120 m Web Mercator pixels, and each item's `visual` is the scene at its 30 m ground pixel.
- The scenes are the ones Planet chose to release for this theme, not a survey of it. See the [catalog README](../README.md#known-limitations) for the limitations every collection shares.

## License and attribution

CC BY 4.0. Attribution: "Tanager STAC Data, available at www.planet.com/data/stac © [YEAR] Planet Labs PBC. All Rights Reserved", with [YEAR] the year of capture, prefaced with "Adapted from" for the Zarr stores. See the [catalog README](../README.md#license-and-attribution).

## Provenance

Produced by [Planet Labs PBC](https://www.planet.com), mirrored from Planet's [Agriculture STAC collection](https://www.planet.com/data/stac/tanager-core-imagery/agriculture/collection.json). The `updated` field of [collection.json](./collection.json) gives the time of the last sync. The Zarr stores are conversions of Planet's HDF5 files with unchanged values. See the [catalog README](../README.md#provenance) for the scripts.
