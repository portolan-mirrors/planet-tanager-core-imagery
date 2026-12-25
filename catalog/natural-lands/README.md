# Tanager-1 Natural Lands

[Open in data browser](https://browser.portolan-sdi.org/#/external/data.source.coop/portolan-mirrors/planet-tanager-core-imagery/natural-lands/collection.json) · [Source repository](https://github.com/portolan-mirrors/planet-tanager-core-imagery) · [Report a problem](https://github.com/portolan-mirrors/planet-tanager-core-imagery/issues) · [Hosting repository](https://source.coop/portolan-mirrors/planet-tanager-core-imagery)

Basic (georeferenced, unprojected) and ortho (georeferenced, projected) core imagery data products from Tanager-1 for Natural Lands applications. This collection mirrors Planet's [Natural Lands](https://www.planet.com/data/stac/browser/tanager-core-imagery/natural-lands/collection.json) collection from its open [Tanager Core Imagery](https://www.planet.com/data/stac/browser/tanager-core-imagery/catalog.json) release. 

It holds 72 scenes acquired from 2024-09-25 to 2025-09-29. Planet describes the places as Nye County, Nevada, United States; Esmeralda County, Nevada, United States; Northridge, Northridge South Neighborhood Council District, Los Angeles, Los Angeles County, California, 91324, United States; Malibu, Los Angeles County, California, United States; Los Angeles County, California, United States; Unincorporated Santa Monica Mountains, Los Angeles County, California, United States; Primera Sección, Partido de Tigre, Buenos Aires, Argentina; Jelanjska, Stanari Municipality, Republika Srpska, Bosnia and Herzegovina; and 48 more. Planet also files some of them in other themes: 18 with [Tanager-1 Agriculture](../agriculture/README.md), 14 with [Tanager-1 Urban](../urban/README.md), 12 with [Tanager-1 Coastal and Water Bodies](../coastal-water-bodies/README.md), 10 with [Tanager-1 Fire](../fire/README.md), 9 with [Tanager-1 Energy and Mining](../energy-mining/README.md), 2 with [Tanager-1 Snow and Ice](../snow-ice/README.md). Their Zarr stores, 286 of them and 268.3 GB in total, live once under `data/`, and an item filed in two themes points at the same stores from both. Imaging modes ([defined in the agent guide](../AGENTS.md#imaging-modes)): 64 standard sensitivity, 8 maximum sensitivity.

## Scenes

| Scene id | Date | Place (Planet's description) | Quality | Mode | Cloud % |
|---|---|---|---|---|---|
| `20240925_185504_87_4001` | 2024-09-25 | Nye County, Nevada, United States | test | standard sensitivity | 2 |
| `20240925_185509_74_4001` | 2024-09-25 | Esmeralda County, Nevada, United States | test | standard sensitivity | 1 |
| `20241025_185051_28_4001` | 2024-10-25 | Northridge, Northridge South Neighborhood Council District, Los Angeles, Los Angeles County, California, 91324, United States | test | standard sensitivity | 1 |
| `20241025_185056_92_4001` | 2024-10-25 | Malibu, Los Angeles County, California, United States | test | standard sensitivity | 50 |
| `20241215_185902_00_4001` | 2024-12-15 | Los Angeles County, California, United States | test | maximum sensitivity | 0 |
| `20241215_185916_33_4001` | 2024-12-15 | Malibu, Los Angeles County, California, United States | test | maximum sensitivity | 0 |
| `20250123_185507_64_4001` | 2025-01-23 | Los Angeles County, California, United States | test | standard sensitivity | 1 |
| `20250123_185518_92_4001` | 2025-01-23 | Unincorporated Santa Monica Mountains, Los Angeles County, California, United States | test | standard sensitivity | 0 |
| `20250213_142717_00_4001` | 2025-02-13 | Primera Sección, Partido de Tigre, Buenos Aires, Argentina | standard | maximum sensitivity | 0 |
| `20250221_102048_16_4001` | 2025-02-21 | Jelanjska, Stanari Municipality, Republika Srpska, Bosnia and Herzegovina | standard | standard sensitivity | 0 |
| `20250222_190233_00_4001` | 2025-02-22 | Nye County, Nevada, United States | standard | standard sensitivity | 0 |
| `20250222_190237_16_4001` | 2025-02-22 | Nye County, Nevada, United States | standard | standard sensitivity | 1 |
| `20250222_190241_32_4001` | 2025-02-22 | Esmeralda County, Nevada, United States | standard | standard sensitivity | 1 |
| `20250223_165538_00_4001` | 2025-02-23 | Jucuapa, Usulután, El Salvador | standard | standard sensitivity | 0 |
| `20250223_165546_32_4001` | 2025-02-23 | Usulután, 3401, El Salvador | standard | standard sensitivity | 0 |
| `20250224_145149_32_4001` | 2025-02-24 | El Algarrobal, Municipio de Profesor Salvador Mazza, General San Martín, Salta, Argentina | standard | standard sensitivity | 0 |
| `20250313_143015_00_4001` | 2025-03-13 | Primera Sección, Partido de Tigre, Buenos Aires, Argentina | standard | maximum sensitivity | 6 |
| `20250331_113403_16_4001` | 2025-03-31 | La Puebla de los Infantes, Sevilla, Andalusia, Spain | standard | standard sensitivity | 0 |
| `20250406_170447_47_4001` | 2025-04-06 | Cantón Isabela, Galápagos, Ecuador | standard | standard sensitivity | 28 |
| `20250407_192229_16_4001` | 2025-04-07 | Los Angeles County, California, United States | standard | standard sensitivity | 0 |
| `20250407_192235_24_4001` | 2025-04-07 | Los Angeles County, California, United States | standard | standard sensitivity | 0 |
| `20250407_192247_40_4001` | 2025-04-07 | Unincorporated Santa Monica Mountains, Los Angeles County, California, United States | standard | standard sensitivity | 0 |
| `20250409_150657_00_4001` | 2025-04-09 | Itapuã do Oeste, Região Geográfica Imediata de Porto Velho, Região Geográfica Intermediária de Porto Velho, Rondônia, North Region, 76861-000, Brazil | standard | standard sensitivity | 0 |
| `20250501_185910_74_4001` | 2025-05-01 | Ajo, Pima County, Arizona, 85321, United States | standard | standard sensitivity | 1 |
| `20250503_064345_16_4001` | 2025-05-03 | Turkkishlak, Ahangaran District, Tashkent Region, Uzbekistan | standard | standard sensitivity | 0 |
| `20250504_025815_32_4001` | 2025-05-04 | Gwan-ri, Taean-gun, South Chungcheong, 32103, South Korea | standard | standard sensitivity | 0 |
| `20250504_092952_87_4001` | 2025-05-04 | Hex Park, Breede Valley Ward 10, Worcester, Breede Valley Local Municipality, Cape Winelands District Municipality, Western Cape, 6849, South Africa | standard | standard sensitivity | 0 |
| `20250509_090323_87_4001` | 2025-05-09 | Northern State, Sudan | standard | standard sensitivity | 0 |
| `20250510_005001_00_4001` | 2025-05-10 | Pilliga, Narrabri Shire Council, New South Wales, 2388, Australia | standard | standard sensitivity | 0 |
| `20250511_011730_87_4001` | 2025-05-11 | Bilibinsky District, Chukotka Autonomous Okrug, Far Eastern Federal District, Russia | standard | standard sensitivity | 2 |
| `20250514_115302_15_4001` | 2025-05-14 | Cantillana, Sevilla, Andalusia, Spain | standard | standard sensitivity | 0 |
| `20250514_223907_74_4001` | 2025-05-14 | Unorganized Borough, Alaska, United States | standard | standard sensitivity | 0 |
| `20250516_121248_87_4001` | 2025-05-16 | Kahi, Communauté rurale de Kahi, Arrondissement de Gniby, Département de Kaffrine, Kaffrine Region, Senegal | standard | standard sensitivity | 0 |
| `20250520_171055_87_4001` | 2025-05-20 | Unorganized North Cochrane, Cochrane District, Northeastern Ontario, Ontario, Canada | standard | standard sensitivity | 0 |
| `20250521_194038_10_4001` | 2025-05-21 | Solano County, California, United States | standard | standard sensitivity | 0 |
| `20250601_104901_58_4001` | 2025-06-01 | Algeria | standard | standard sensitivity | 0 |
| `20250606_030446_90_4001` | 2025-06-06 | Nanutarra, Shire Of Ashburton, Western Australia, 6751, Australia | standard | standard sensitivity | 0 |
| `20250606_090504_75_4001` | 2025-06-06 | Red Sea, Egypt | standard | standard sensitivity | 7 |
| `20250606_152952_74_4001` | 2025-06-06 | Milluni Bajo, El Alto, Pedro Domingo Murillo, La Paz, Bolivia | standard | standard sensitivity | 0 |
| `20250608_014315_58_4001` | 2025-06-08 | Mcarthur, Roper Gulf Region, Northern Territory, 0852, Australia | standard | standard sensitivity | 0 |
| `20250608_074757_58_4001` | 2025-06-08 | Hat District, Al Mahrah Governorate, Yemen | standard | standard sensitivity | 53 |
| `20250608_091605_90_4001` | 2025-06-08 | Çumra, Konya, Central Anatolia Region, 42500, Turkey | standard | standard sensitivity | 2 |
| `20250626_082641_74_4001` | 2025-06-26 | Uachave, Cidade de Quelimane, Zambezia Province, Zona Centro, 2400, Mozambique | standard | standard sensitivity | 0 |
| `20250626_144415_59_4001` | 2025-06-26 | Primera Sección, Partido de Tigre, Buenos Aires, Argentina | standard | standard sensitivity | 0 |
| `20250724_144826_58_4001` | 2025-07-24 | Primera Sección, Partido de Tigre, Buenos Aires, Argentina | standard | standard sensitivity | 0 |
| `20250724_190927_83_4001` | 2025-07-24 | Sevier County, Utah, United States | standard | standard sensitivity | 2 |
| `20250726_192403_06_4001` | 2025-07-26 | Simi Valley, Ventura County, California, United States | standard | maximum sensitivity | 2 |
| `20250726_192422_87_4001` | 2025-07-26 | Unincorporated Santa Monica Mountains, Los Angeles County, California, United States | standard | maximum sensitivity | 1 |
| `20250729_185845_51_4001` | 2025-07-29 | Heroica Caborca, Caborca, Sonora, 83600, Mexico | standard | standard sensitivity | 8 |
| `20250729_185850_46_4001` | 2025-07-29 | Caborca, Sonora, Mexico | standard | standard sensitivity | 2 |
| `20250806_164239_82_4001` | 2025-08-06 | Knoxdale-Merivale, Nepean, Ottawa, Eastern Ontario, Ontario, Canada | standard | standard sensitivity | 0 |
| `20250806_164245_93_4001` | 2025-08-06 | Rideau-Jock, Ottawa, Eastern Ontario, Ontario, Canada | standard | standard sensitivity | 0 |
| `20250812_110905_82_4001` | 2025-08-12 | Kleingartach, Eppingen, Verwaltungsgemeinschaft Eppingen, Landkreis Heilbronn, Baden-Württemberg, Germany | standard | standard sensitivity | 0 |
| `20250824_171853_67_4001` | 2025-08-24 | Fraternidad Antorchista, Othón P. Blanco, Quintana Roo, 77029, Mexico | standard | standard sensitivity | 7 |
| `20250824_171857_84_4001` | 2025-08-24 | Corozal Town, Corozal, Belize | standard | standard sensitivity | 6 |
| `20250827_091448_68_4001` | 2025-08-27 | Kafue District, Lusaka Province, Zambia | standard | standard sensitivity | 0 |
| `20250827_091452_85_4001` | 2025-08-27 | Kafue District, Lusaka Province, Zambia | standard | standard sensitivity | 0 |
| `20250827_091457_00_4001` | 2025-08-27 | Lubombo, Mazabuka District, Southern Province, Zambia | standard | standard sensitivity | 0 |
| `20250829_092857_80_4001` | 2025-08-29 | Zambezi, Namibia | standard | standard sensitivity | 0 |
| `20250829_092903_90_4001` | 2025-08-29 | Chobe District, Botswana | standard | standard sensitivity | 0 |
| `20250829_093133_42_4001` | 2025-08-29 | Mier Local Municipality, ZF Mgcawu District Municipality, Northern Cape, South Africa | standard | standard sensitivity | 0 |
| `20250831_185120_93_4001` | 2025-08-31 | Municipio de Loreto, Baja California Sur, Mexico | standard | standard sensitivity | 1 |
| `20250902_190116_02_4001` | 2025-09-02 | Sevier County, Utah, United States | standard | standard sensitivity | 22 |
| `20250902_190121_86_4001` | 2025-09-02 | Piute County, Utah, United States | standard | standard sensitivity | 43 |
| `20250918_112731_80_4001` | 2025-09-18 | Serémange-Erzange, Thionville, Moselle, Grand Est, Metropolitan France, 57290, France | standard | standard sensitivity | 0 |
| `20250918_112737_91_4001` | 2025-09-18 | Rezonville, Rezonville-Vionville, Metz, Moselle, Grand Est, Metropolitan France, 57130, France | standard | standard sensitivity | 0 |
| `20250920_193148_33_4001` | 2025-09-20 | Warner Center, Woodland Hills-Warner Center Neighborhood Council District, Los Angeles, Los Angeles County, California, 91367, United States | standard | maximum sensitivity | 3 |
| `20250920_193207_61_4001` | 2025-09-20 | Malibu, Los Angeles County, California, United States | standard | maximum sensitivity | 42 |
| `20250926_092059_95_4001` | 2025-09-26 | El Gouna, Red Sea, 84513, Egypt | standard | standard sensitivity | 8 |
| `20250928_111052_93_4001` | 2025-09-28 | Tchintabaraden, Tahoua Region, Niger | standard | standard sensitivity | 0 |
| `20250929_085917_91_4001` | 2025-09-29 | Horo Guduru, Oromia Region, Ethiopia | standard | standard sensitivity | 0 |
| `20250929_085922_06_4001` | 2025-09-29 | Horo Guduru, Oromia Region, Ethiopia | standard | standard sensitivity | 1 |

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

- 8 of the 72 scenes have Planet's `quality_category` `test`, which Planet gives an image that misses its sun-altitude, off-nadir or saturation thresholds: `20240925_185504_87_4001`, `20240925_185509_74_4001`, `20241025_185051_28_4001`, `20241025_185056_92_4001`, `20241215_185902_00_4001`, `20241215_185916_33_4001`, `20250123_185507_64_4001`, `20250123_185518_92_4001`.
- Planet published no surface reflectance for `20250606_152952_74_4001`; only the radiance stores exist for it.
- The thumbnail is a contact sheet of six scenes' centres, not a map of the collection. `overview.tif` is the mosaic of the scenes' map images at 120 m Web Mercator pixels, and each item's `visual` is the scene at its 30 m ground pixel.
- The scenes are the ones Planet chose to release for this theme, not a survey of it. See the [catalog README](../README.md#known-limitations) for the limitations every collection shares.

## License and attribution

CC BY 4.0. Attribution: "Tanager STAC Data, available at www.planet.com/data/stac © [YEAR] Planet Labs PBC. All Rights Reserved", with [YEAR] the year of capture, prefaced with "Adapted from" for the Zarr stores. See the [catalog README](../README.md#license-and-attribution).

## Provenance

Produced by [Planet Labs PBC](https://www.planet.com), mirrored from Planet's [Natural Lands STAC collection](https://www.planet.com/data/stac/tanager-core-imagery/natural-lands/collection.json). The `updated` field of [collection.json](./collection.json) gives the time of the last sync. The Zarr stores are conversions of Planet's HDF5 files with unchanged values. See the [catalog README](../README.md#provenance) for the scripts.
