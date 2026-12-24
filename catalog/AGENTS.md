# AGENTS.md: Planet Tanager Core Imagery

Guidance for agents and scripts that read this catalog. Every fact here is quoted from Planet's STAC or documentation, or measured from the published files with the query beside it.

The root is `https://data.source.coop/portolan-mirrors/planet-tanager-core-imagery/catalog.json`. The [README](README.md) explains what the data is. This file explains how to read it.

## Layout

```text
catalog.json
<collection>/collection.json        one of Planet's nine themes
<collection>/items.parquet          stac-geoparquet copy of the items
<collection>/<scene>/<scene>.json   one STAC item per scene
data/<scene>/<scene>_<product>.zarr Zarr v3 stores, product = ortho_sr | ortho_radiance | basic_sr | basic_radiance
```

A scene id such as `20250114_062056_92_4001` is Planet's. It starts with the UTC acquisition date and time. A scene filed in two themes has an item in each collection, and both items point at the same four stores. Join scenes across collections on `id`. No other key joins them.

## Find scenes with DuckDB

Each collection's `items.parquet` has one row per item. The asset hrefs are struct fields:

```sql
SELECT id, datetime, quality_category, collection_mode, cloud_percent,
       assets.ortho_sr_zarr.href AS ortho_sr
FROM read_parquet('https://data.source.coop/portolan-mirrors/planet-tanager-core-imagery/ghg-plumes/items.parquet')
ORDER BY datetime;
```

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

## What is in a store

Open a store with `xarray.open_zarr(url)`. It has consolidated metadata, so opening it reads one metadata document.

| Variable | Dims | Stores | Notes |
|---|---|---|---|
| `toa_radiance` | (wavelength, y, x) | radiance | W/(m² sr µm), float32 |
| `surface_reflectance` | (wavelength, y, x) | SR | 0 to 1, float32 |
| `surface_reflectance_uncertainty` | (wavelength, y, x) | SR | same units as reflectance |
| `beta_cloud_mask`, `beta_cirrus_mask`, `nodata_pixels` | (y, x) | all | uint8, fill 255 |
| `sensor_zenith`, `sensor_azimuth`, `sun_zenith`, `sun_azimuth` | (y, x) | all | degrees |
| `sensor_to_ground_path_length` | (y, x) | all | metres |
| `aerosol_optical_depth`, `column_water_vapour` | (y, x) | SR | unitless; g/cm² |
| `time` | (y, x) | ortho | decoded to datetime64 |

Coordinates along `wavelength`: `fwhm` (nm) in every store, `good_wavelengths` (1 or 0) in SR stores, and `applied_radiometric_coefficients` in radiance stores. The basic stores use dims `along_track` and `cross_track` in place of `y` and `x`. They carry 2D `latitude` and `longitude` coordinates and a `line_time` per line.

The STAC item repeats the variables under `cube:variables` and gives each one's stored minimum and maximum in `bands[].statistics`. Read those before you plot.

## Georeferencing

An ortho store is a UTM grid at 30 m. Its CRS is in `proj:code` on the item asset and on the store root, and in the CF `spatial_ref` variable. `x` and `y` are pixel centres. The root attributes `spatial:transform` and `spatial:shape` follow the [zarr-conventions spatial](https://github.com/zarr-conventions/spatial) convention. The UTM zone changes from scene to scene, so project a longitude and latitude into each scene's own CRS:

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

A basic store has no map grid. Find the nearest pixel in its latitude and longitude arrays, then index by position:

```python
import numpy as np
import xarray as xr

url = ("https://data.source.coop/portolan-mirrors/planet-tanager-core-imagery/data/"
       "20250114_062056_92_4001/20250114_062056_92_4001_basic_radiance.zarr")
ds = xr.open_zarr(url)
lat, lon = ds.latitude.values, ds.longitude.values
i, j = np.unravel_index(np.nanargmin((lat - 28.02) ** 2 + (lon - 69.73) ** 2), lat.shape)
radiance = ds.toa_radiance.isel(along_track=i, cross_track=j).compute()
print(radiance.sel(wavelength=2300, method="nearest").item())
```

## Chunking and read cost

Cubes are stored with inner chunks of (8 bands, 64, 64) pixels inside shards of 8 bands by the whole image. So:

- one pixel spectrum reads 54 inner chunks, about 3 MB for an ortho SR store;
- one band map reads one shard, every inner chunk of 8 bands;
- a 64 by 64 pixel window across all bands reads the same 54 inner chunks as one pixel.

`xr.open_zarr` gives dask chunks of one shard. Pass `chunks={}` and select before `.compute()`. Never `.load()` a whole cube unless you mean to fetch its 1 to 2 GB.

## Quirks

- The fill value -9999 becomes NaN when xarray decodes. The uint8 masks then decode to float32, with 255 as NaN. Pass `mask_and_scale=False` to `open_zarr` to get the raw uint8 values back.
- `good_wavelengths` is Planet's flag, and Planet does not document its criterion. In SR stores the flagged bands fall in two runs. Count them for any store with `int((ds.good_wavelengths == 0).sum())`, and drop them with `ds.where(ds.good_wavelengths == 1, drop=True)` before fitting spectra.
- Wavelengths are not identical in every scene. Select bands with `method="nearest"` rather than by index, and resample before you stack scenes.
- Stored surface reflectance values reach below 0 and above 1 in some pixels. `bands[].statistics` on each SR asset gives that store's minimum and maximum.
- Planet published no surface reflectance for a few scenes, so their items have no `basic_sr_zarr` or `ortho_sr_zarr`. Check `assets` before you read one.
- `ortho_ql_ch4`, `ql_ch4_json` and `recent_monthly_mosaic` exist only for the scenes Planet filed in `ghg-plumes`. Two of those scenes are also in `agriculture` or `urban`, and carry the same assets there. Planet calls the quicklook "not quantitative".
- The visual, mask and geolocation COGs and the original HDF5 files are on Planet's bucket at `storage.googleapis.com`, not on Source Cooperative. They support range requests and CORS.

## Provenance

The stores are conversions of Planet's HDF5 files by `tools/convert_zarr.py` in the [source repository](https://github.com/portolan-mirrors/planet-tanager-core-imagery). Values are copied unchanged. Each item keeps the original file as an asset with the `source` role, with its `file:checksum`. The store root attributes `source`, `planet_item_id` and `planet_asset` name the file it came from.
