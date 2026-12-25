# AGENTS.md: Planet Tanager Core Imagery

Guidance for agents and scripts that read this catalog. Every fact here is quoted from Planet's STAC or documentation, or measured from the published files with the query beside it.

The root is `https://data.source.coop/portolan-mirrors/planet-tanager-core-imagery/catalog.json`. The [README](README.md) explains what the data is. This file explains how to read it.

## Layout

```text
catalog.json
<collection>/collection.json        one of Planet's nine themes
<collection>/items.parquet          stac-geoparquet copy of the items
<collection>/footprints.parquet     scene polygons and attributes as GeoParquet, one row per scene
<collection>/footprints.pmtiles     the same footprints as vector tiles, for the map
<collection>/overview.tif           RGBA COG mosaic of the scenes' map images, Web Mercator
<collection>/<scene>/<scene>.json   one STAC item per scene
<collection>/<scene>/<scene>_visual.tif  the scene's true-colour map image (asset `visual`)
data/<scene>/<scene>_<product>.zarr Zarr v3 stores, product = ortho_sr | ortho_radiance | basic_sr | basic_radiance
                                    (a later conversion: <scene>_<product>.<id>.zarr, see below)
```

A scene id such as `20250114_062056_92_4001` is Planet's. It starts with the UTC acquisition date and time. A scene filed in two themes has an item in each collection, and both items point at the same stores (four, or two for a scene without surface reflectance). Join scenes across collections on `id`. No other key joins them.

Take a store's URL from its item's asset `href`; do not build it from the scene id. If Planet replaces an HDF5 file, the mirror converts the new version into a new store, `<scene>_<product>.<id>.zarr` (the stores of scenes added later are named this way too), and the item moves to it. The older store stays published, unchanged, for anyone who cited it.

## Find scenes with DuckDB

Each collection's `items.parquet` has one row per item. The asset hrefs are struct fields:

```sql
SELECT id, datetime, quality_category, collection_mode, cloud_percent,
       assets.ortho_sr_zarr.href AS ortho_sr
FROM read_parquet('https://data.source.coop/portolan-mirrors/planet-tanager-core-imagery/ghg-plumes/items.parquet')
ORDER BY datetime
LIMIT 3;
```

It returns `3` rows, the three earliest GHG scenes. Drop the `LIMIT` for all of them.

The collections carry different asset sets, so pass `union_by_name = true` when you read several at once. This finds the scenes Planet filed in more than one theme:

```sql
SELECT id, list(collection ORDER BY collection) AS themes
FROM read_parquet([
  'https://data.source.coop/portolan-mirrors/planet-tanager-core-imagery/ghg-plumes/items.parquet',
  'https://data.source.coop/portolan-mirrors/planet-tanager-core-imagery/energy-mining/items.parquet',
  'https://data.source.coop/portolan-mirrors/planet-tanager-core-imagery/natural-lands/items.parquet',
  'https://data.source.coop/portolan-mirrors/planet-tanager-core-imagery/agriculture/items.parquet',
  'https://data.source.coop/portolan-mirrors/planet-tanager-core-imagery/coastal-water-bodies/items.parquet',
  'https://data.source.coop/portolan-mirrors/planet-tanager-core-imagery/urban/items.parquet',
  'https://data.source.coop/portolan-mirrors/planet-tanager-core-imagery/snow-ice/items.parquet',
  'https://data.source.coop/portolan-mirrors/planet-tanager-core-imagery/fire/items.parquet',
  'https://data.source.coop/portolan-mirrors/planet-tanager-core-imagery/rocx2025/items.parquet'
], union_by_name = true)
GROUP BY id
HAVING count(*) > 1
ORDER BY id
LIMIT 5;
```

It returns `5` rows.

## What is in a store

Open a store with `xarray.open_zarr(url)`. It has consolidated metadata, so opening it reads one metadata document.

| Variable | Dims | Stores | Notes |
|---|---|---|---|
| `toa_radiance` | (wavelength, y, x) | radiance | W/(m² sr µm), float32 |
| `surface_reflectance` | (wavelength, y, x) | SR | unitless, mostly 0 to 1 (see Quirks), float32 |
| `surface_reflectance_uncertainty` | (wavelength, y, x) | SR | same units as reflectance |
| `beta_cloud_mask`, `beta_cirrus_mask`, `nodata_pixels` | (y, x) | all | uint8, fill 255 |
| `sensor_zenith`, `sensor_azimuth`, `sun_zenith`, `sun_azimuth` | (y, x) | all | degrees |
| `sensor_to_ground_path_length` | (y, x) | all | metres |
| `aerosol_optical_depth`, `column_water_vapour` | (y, x) | SR | unitless; g/cm² |
| `time` | (y, x) | ortho | decoded to datetime64 |

Coordinates along `wavelength`: `fwhm` (nm) in every store, `good_wavelengths` (1 or 0) in SR stores, and `applied_radiometric_coefficients` in radiance stores. The basic stores use dims `along_track` and `cross_track` in place of `y` and `x`. They carry 2D `latitude` and `longitude` coordinates and a `line_time` per line.

The STAC item repeats the variables under `cube:variables` and gives the stored minimum and maximum of every variable except `time` in `bands[].statistics`. Read those before you plot.

## Georeferencing

An ortho store is a UTM grid at 30 m. Its CRS is in `proj:code` on the item asset and on the store root, and in the CF `spatial_ref` variable. `x` and `y` are pixel centres. The [zarr-conventions spatial](https://github.com/zarr-conventions/spatial) `spatial:transform` and `spatial:shape` of each level are in the root `multiscales` layout (see [Overviews](#overviews)), and the full-resolution gridded arrays carry them as array attributes. The UTM zone changes from scene to scene, so project a longitude and latitude into each scene's own CRS:

```python
import xarray as xr
from pyproj import Transformer

url = ("https://data.source.coop/portolan-mirrors/planet-tanager-core-imagery/data/"
       "20250114_062056_92_4001/20250114_062056_92_4001_ortho_sr.zarr")
ds = xr.open_zarr(url)
crs = ds.attrs["proj:code"]
x, y = Transformer.from_crs("EPSG:4326", crs, always_xy=True).transform(69.73, 28.02)
spectrum = ds.surface_reflectance.sel(x=x, y=y, method="nearest").compute()
print(crs, int(spectrum.notnull().sum()), "valid bands")
```

It prints `EPSG:32642 426 valid bands`.

A basic store has no map grid. Find the nearest pixel in its latitude and longitude arrays, then index by position:

```python
import numpy as np
import xarray as xr

url = ("https://data.source.coop/portolan-mirrors/planet-tanager-core-imagery/data/"
       "20250114_062056_92_4001/20250114_062056_92_4001_basic_radiance.zarr")
ds = xr.open_zarr(url)
lat, lon = ds.latitude.values, ds.longitude.values
# Scale longitude by cos(latitude) so the distance is roughly isotropic away from the equator.
d2 = (lat - 28.02) ** 2 + ((lon - 69.73) * np.cos(np.radians(28.02))) ** 2
i, j = np.unravel_index(np.nanargmin(d2), lat.shape)
radiance = ds.toa_radiance.isel(along_track=i, cross_track=j).compute()
print(radiance.sel(wavelength=2300, method="nearest").item())
```

It prints `0.96807` and more digits: the radiance at 2300 nm.

## Overviews

Every store has an overview pyramid of its main cube (`toa_radiance`, or `surface_reflectance`): groups `overview_2x`, `overview_4x` and `overview_8x` hold the cube averaged over 2x2, 4x4 and 8x8 full-resolution pixels, skipping the fill value. Each level has `wavelength` and `fwhm`, and `x`/`y` (ortho) or averaged `latitude`/`longitude` (basic). The root attribute `multiscales` lists the levels in the [zarr-conventions multiscales](https://github.com/zarr-conventions/multiscales) layout form, with each level's `spatial:shape`, and for an ortho store its `spatial:transform` (a basic store's levels have none: their positions come from the level's `latitude` and `longitude`). The full-resolution cube stays at the root, so the spectrum queries above are unchanged. Open a level by group for a quick band map:

```python
import xarray as xr

url = ("https://data.source.coop/portolan-mirrors/planet-tanager-core-imagery/data/"
       "20241004_081921_28_4001/20241004_081921_28_4001_ortho_sr.zarr")
lv = xr.open_zarr(url, group="overview_8x")
band = lv.surface_reflectance.sel(wavelength=860, method="nearest").compute()
print(lv.attrs["spatial:transform"][0], band.shape)
```

It prints `240.0 (130, 118)`: at 8x a pixel is 240 m on a side, and the 1040 by 943 scene is 130 by 118.

## Map images and overviews

Each item's `visual` asset is a map image this mirror renders, for display only. Use the Zarr stores for any measurement.

- **Bands.** Red, green and blue are the surface reflectance bands nearest 665, 565 and 490 nm. Planet's [Tanager Product Specification](https://planet.widen.net/s/g7hkc69nvr/planet-userdocumentation-tanager) (November 2025, Table 3-D) lists these for its own visual product: "3-band natural color: red band (665 nm), green band (565 nm), blue band (490 nm)". The nearest Tanager bands are about 1 nm away (for example 665.9, 565.8 and 490.9 nm in `20250114_062056_92_4001`). The asset description names the bands used for each scene.
- **No false colour.** Planet gives no false-colour combination for Tanager, and a web map draws one image per item, so every collection gets natural colour. For a near-infrared view, read the band nearest 860 nm from a store, as in [Overviews](#overviews).
- **Stretch.** Reflectance from 0 to the collection's maximum maps to grey levels 1 to 255, with a display gamma of 1.6. The maximum is the same for every scene of a collection, so neighbouring scenes match: 0.3 for most, 0.35 for `energy-mining` (bright desert fields) and 0.9 for `snow-ice`. Clouds and snow above the maximum show white. Grey level 0 and alpha 0 mark pixels where a band has no value.
- **Grid.** Each image is an 8-bit RGBA COG in EPSG:3857 with internal overviews, at the scene's 30 m ground pixel (or coarser, so that no side exceeds 2048 pixels). The asset's `gsd` is the ground pixel.
- **No reflectance.** For the few scenes without surface reflectance, `visual` is Planet's `ortho_visual` COG warped to Web Mercator, in Planet's colours. Its asset description says so.

Planet's `ortho_visual` is in the scene's UTM zone, and the `recent_monthly_mosaic` of some items is a PlanetScope image, not Tanager. So `visual` has the roles `visual` and `overview`, and a data browser draws it in place of either.

Each collection's `overview.tif` mosaics the `visual` images at a Web Mercator pixel of 120 m (60 m for `fire`, 45 m for `rocx2025`), with the newest scene on top. Its asset's `gsd` gives that pixel size, which is coarser than the Web Mercator pixel of most of the images (their 30 m ground pixel over the cosine of the latitude, so far coarser for a polar scene), so zooming in past the overview gains detail.

## Chunking and read cost

Cubes are stored with inner chunks of (8 bands, 64, 64) pixels inside shards of 8 bands by the whole image. So:

- one pixel spectrum reads 54 inner chunks, a few megabytes;
- one band map reads one shard, every inner chunk of 8 bands;
- a 64 by 64 pixel window aligned to the 64-pixel grid, across all bands, reads the same 54 inner chunks as one pixel; an unaligned window touches up to four times as many.

Each overview level (below) uses chunks of 1 band by up to 256 by 256 pixels (the whole level side where it is smaller) in shards of 8 bands by the whole level, so one band map at 4x reads a few small chunks.

`xr.open_zarr` gives dask chunks of one shard. Pass `chunks={}` and select before `.compute()`. Never `.load()` a whole cube unless you mean to fetch most of the store, whose size is the asset's `file:size`.

## Imaging modes

Each item's `collection_mode` is how Tanager scanned the scene. Planet's STAC gives no definition of the values, so this section takes them from Planet's [Tanager documentation](https://docs.planet.com/data/imagery/tanager/):

- `standard_sensitivity` (1x8 ms): the ground scan is slowed just enough to keep the pixels square, which gives the longest strips (Planet lists 18 to 481.2 km).
- `maximum_sensitivity` (4x8 ms): faster back-nodding slows the ground scan further, for a higher signal-to-noise ratio over shorter strips (18 to 65.9 km).
- `glint` (1x8 ms): has the same strip lengths as standard sensitivity. Planet lists the mode but does not describe it. Its name suggests pointing at sun glint, which brightens dark water, and methane studies use it offshore. That is an inference, not Planet's definition.

## Quirks

- Each array's fill value is both its CF `_FillValue` and its Zarr `fill_value`: -9999 for the float fields and 255 for the uint8 masks, so readers that take nodata from either agree. The fill value -9999 becomes NaN when xarray decodes. The uint8 masks then decode to float32, with 255 as NaN. Pass `mask_and_scale=False` to `open_zarr` to get the raw uint8 values back.
- `good_wavelengths` is Planet's flag, and Planet does not document its criterion. In SR stores the flagged bands fall in two runs. Count them for any store with `int((ds.good_wavelengths == 0).sum())`, and keep the others with `ds.isel(wavelength=np.flatnonzero(ds.good_wavelengths.values == 1))` before fitting spectra.
- Wavelengths are not identical in every scene. Select bands with `method="nearest"` rather than by index, and resample before you stack scenes.
- Stored surface reflectance values reach below 0 and above 1 in some pixels. `bands[].statistics` on each SR asset gives that store's minimum and maximum.
- Planet published no surface reflectance for a few scenes, so their items have no `basic_sr_zarr` or `ortho_sr_zarr`. Check `assets` before you read one.
- `ortho_ql_ch4`, `ql_ch4_json` and `recent_monthly_mosaic` exist only for the scenes Planet filed in `ghg-plumes`. `20250114_062056_92_4001` is also in `agriculture` and carries the same assets there. `20250703_063928_86_4001` is in `ghg-plumes` and `urban` and has none of the three in either. Planet calls the quicklook "not quantitative".
- Planet's visual, mask and geolocation COGs and the original HDF5 files are on Planet's bucket at `storage.googleapis.com`, not on Source Cooperative. They support range requests and CORS.

## Provenance

The stores are conversions of Planet's HDF5 files by `tools/convert_zarr.py` in the [source repository](https://github.com/portolan-mirrors/planet-tanager-core-imagery). Values are copied unchanged. Each item keeps the original file as an asset with the `source` role, with its `file:checksum`. The store root attributes `source`, `planet_item_id` and `planet_asset` name the file it came from.
