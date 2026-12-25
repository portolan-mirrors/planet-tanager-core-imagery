# Planet Tanager Core Imagery

[Open in data browser](https://browser.portolan-sdi.org/#/external/data.source.coop/portolan-mirrors/planet-tanager-core-imagery/catalog.json) · [Source repository](https://github.com/portolan-mirrors/planet-tanager-core-imagery) · [Report a problem](https://github.com/portolan-mirrors/planet-tanager-core-imagery/issues) · [Hosting repository](https://source.coop/portolan-mirrors/planet-tanager-core-imagery)

Tanager-1 is Planet's imaging spectrometer. Planet's [Tanager documentation](https://docs.planet.com/data/imagery/tanager/) says it captures "approximately 426 Bands with ~5 nm spacing between an approximate range of 380-2500 nm at 30 meters per pixel resolution", and that the first satellite launched in August 2024. Each pixel of a scene holds a full spectrum from the violet to the shortwave infrared, so a reader can tell minerals, crops, water and gas plumes apart by their absorption features rather than by colour alone.

Planet releases a sample of Tanager scenes as open data in its [Tanager Core Imagery STAC catalog](https://www.planet.com/data/stac/browser/tanager-core-imagery/catalog.json). This catalog mirrors all of it: 153 distinct scenes acquired from 2024-09-25 to 2025-10-29, filed in Planet's nine theme collections. 123 scenes appear in two themes, so the collections hold 276 items in total. A scene in two themes points at the same Zarr stores from both.

## What this mirror adds

Planet publishes the spectral cubes as HDF-EOS5 files, which a reader can open in parts only through an HDF5 library over range requests, and which map clients do not read. This mirror converts every one of them to a [Zarr v3](https://zarr.dev/) store that clients read in parts over HTTPS: 608 stores, 577.7 GB in total. Each scene has up to four, one per HDF5 file Planet published (a scene without surface reflectance has only the two radiance stores):

| Asset key | Product | Grid |
|---|---|---|
| `ortho_sr_zarr` | Surface reflectance with its per-band uncertainty | Orthorectified, UTM, 30 m |
| `ortho_radiance_zarr` | Top-of-atmosphere radiance | Orthorectified, UTM, 30 m |
| `basic_sr_zarr` | Surface reflectance with its per-band uncertainty | Unprojected swath with latitude/longitude arrays |
| `basic_radiance_zarr` | Top-of-atmosphere radiance | Unprojected swath with latitude/longitude arrays |

Values are copied unchanged. The band centre `wavelength` (nm) is the dimension coordinate of each cube, with the band `fwhm` (nm) beside it, so `ds.sel(wavelength=2200, method="nearest")` picks a band. The masks, view and sun angles, path length and (for reflectance) aerosol optical depth and water vapour from the HDF5 file are in the same store. The [agent guide](AGENTS.md) documents the layout, chunking and georeferencing.

The visual RGB, usable data mask and geolocation COGs, the original HDF5 files, the thumbnails and, for most scenes Planet filed under methane, the methane quicklooks stay at Planet's Google Cloud bucket. The items link them in place, with the HDF5 files under the `source` role.

For the map, this mirror renders each scene's surface reflectance at the bands nearest 665, 565 and 490 nm, the red, green and blue Planet's product specification gives for its own visual product, into an 8-bit RGBA COG in Web Mercator (the item asset `visual`), on one fixed stretch per collection. Each collection's `overview.tif` is a mosaic of those images. The [agent guide](AGENTS.md#map-images-and-overviews) gives the stretches and why there is no false-colour image.

## Quickstart

The spectrum of one pixel, read straight from a published store with [xarray](https://xarray.dev/). It fetches a few megabytes of the 1.9 GB store.

The examples need `pip install 'xarray>=2025.1' 'zarr>=3.1' fsspec aiohttp requests dask`, plus `pyproj` and `duckdb` for the [agent guide](AGENTS.md)'s recipes.

```python
import xarray as xr

url = ("https://data.source.coop/portolan-mirrors/planet-tanager-core-imagery/data/"
       "20241004_081921_28_4001/20241004_081921_28_4001_ortho_sr.zarr")
ds = xr.open_zarr(url)
spectrum = ds.surface_reflectance.sel(x=622665, y=3907005, method="nearest").compute()
print(spectrum.sel(wavelength=[450, 550, 860, 1650, 2200], method="nearest").values.round(3))
```

The point is in UTM zone 37N (EPSG:32637), in the scene near Deir ez-Zor, Syria, in [Tanager-1 GHGs and Other Gases](ghg-plumes/README.md). The query prints `[0.135 0.241 0.371 0.419 0.368]`.

Every store also has an overview pyramid of its main cube, in groups `overview_2x`, `overview_4x` and `overview_8x` (averages over 2x2, 4x4 and 8x8 pixels, fill value skipped, `wavelength` and `fwhm` on every level), declared in the root `multiscales` attribute. A band map from the 4x level:

```python
import xarray as xr

url = ("https://data.source.coop/portolan-mirrors/planet-tanager-core-imagery/data/"
       "20241004_081921_28_4001/20241004_081921_28_4001_ortho_sr.zarr")
lv = xr.open_zarr(url, group="overview_4x")
nir = lv.surface_reflectance.sel(wavelength=860, method="nearest").compute()
print(nir.shape, lv.attrs["spatial:transform"][0])
```

It prints `(260, 236) 120.0`: at 4x a pixel is 120 m. The [agent guide](AGENTS.md#overviews) describes the levels.

## Collections

| Collection | Items | Acquired | Docs |
|---|---|---|---|
| [Tanager-1 GHGs and Other Gases](https://browser.portolan-sdi.org/#/external/data.source.coop/portolan-mirrors/planet-tanager-core-imagery/ghg-plumes/collection.json) | 8 | 2024-10-04 to 2025-07-03 | [README](ghg-plumes/README.md) · [AGENTS.md](ghg-plumes/AGENTS.md) |
| [Tanager-1 Energy and Mining](https://browser.portolan-sdi.org/#/external/data.source.coop/portolan-mirrors/planet-tanager-core-imagery/energy-mining/collection.json) | 17 | 2024-09-25 to 2025-09-11 | [README](energy-mining/README.md) · [AGENTS.md](energy-mining/AGENTS.md) |
| [Tanager-1 Natural Lands](https://browser.portolan-sdi.org/#/external/data.source.coop/portolan-mirrors/planet-tanager-core-imagery/natural-lands/collection.json) | 72 | 2024-09-25 to 2025-09-29 | [README](natural-lands/README.md) · [AGENTS.md](natural-lands/AGENTS.md) |
| [Tanager-1 Agriculture](https://browser.portolan-sdi.org/#/external/data.source.coop/portolan-mirrors/planet-tanager-core-imagery/agriculture/collection.json) | 44 | 2025-01-14 to 2025-09-29 | [README](agriculture/README.md) · [AGENTS.md](agriculture/AGENTS.md) |
| [Tanager-1 Coastal and Water Bodies](https://browser.portolan-sdi.org/#/external/data.source.coop/portolan-mirrors/planet-tanager-core-imagery/coastal-water-bodies/collection.json) | 43 | 2025-02-23 to 2025-10-29 | [README](coastal-water-bodies/README.md) · [AGENTS.md](coastal-water-bodies/AGENTS.md) |
| [Tanager-1 Urban](https://browser.portolan-sdi.org/#/external/data.source.coop/portolan-mirrors/planet-tanager-core-imagery/urban/collection.json) | 58 | 2024-10-25 to 2025-10-29 | [README](urban/README.md) · [AGENTS.md](urban/AGENTS.md) |
| [Tanager-1 Snow and Ice](https://browser.portolan-sdi.org/#/external/data.source.coop/portolan-mirrors/planet-tanager-core-imagery/snow-ice/collection.json) | 7 | 2025-04-11 to 2025-06-06 | [README](snow-ice/README.md) · [AGENTS.md](snow-ice/AGENTS.md) |
| [Tanager-1 Fire](https://browser.portolan-sdi.org/#/external/data.source.coop/portolan-mirrors/planet-tanager-core-imagery/fire/collection.json) | 11 | 2024-12-15 to 2025-09-20 | [README](fire/README.md) · [AGENTS.md](fire/AGENTS.md) |
| [Tanager-1 ROCX 2025](https://browser.portolan-sdi.org/#/external/data.source.coop/portolan-mirrors/planet-tanager-core-imagery/rocx2025/collection.json) | 16 | 2025-07-04 to 2025-10-29 | [README](rocx2025/README.md) · [AGENTS.md](rocx2025/AGENTS.md) |

## License and attribution

Planet publishes this data under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). The description of Planet's [Tanager Core Imagery catalog](https://www.planet.com/data/stac/tanager-core-imagery/catalog.json) sets the attribution:

> Use the following attribution for any redistribution of the Licensed Materials, "Tanager STAC Data, available at www.planet.com/data/stac © [YEAR] Planet Labs PBC. All Rights Reserved", and preface with "Adapted from..." for any Adapted Material. Where [YEAR] means the year in which the data was captured by the Tanager satellite, as indicated for each data collection.

So a reuser of the Zarr stores in this mirror, which are adapted material, writes for a 2025 scene: "Adapted from Tanager STAC Data, available at www.planet.com/data/stac © 2025 Planet Labs PBC. All Rights Reserved". The year is the first four digits of the scene id.

## Provenance

The producer of every product is [Planet Labs PBC](https://www.planet.com). Planet's [Tanager documentation](https://docs.planet.com/data/imagery/tanager/) says the radiance is converted from digital numbers "into physical radiance units (W/(m²_sr_μm))", and that per-pixel surface reflectance "values are calculated using the ISOFIT (v2.9.5) (Imaging Spectrometer Optimal FITting) python package".

This catalog is a mirror, not Planet's publication. It is rebuilt from Planet's STAC: each collection's `updated` field gives the time of its last sync. The [source repository](https://github.com/portolan-mirrors/planet-tanager-core-imagery) holds the scripts: `tools/crawl_source.py` reads Planet's STAC, `tools/convert_all.py` and `tools/convert_zarr.py` download and convert each HDF5 file, `tools/upload_zarr.py` uploads the stores, and `tools/build_catalog.py` and `tools/build_docs.py` write the STAC and these pages. A scheduled job checks Planet's STAC every day and adds new scenes; see [how this mirror stays current](https://github.com/portolan-mirrors/planet-tanager-core-imagery#how-this-mirror-stays-current).

## Known limitations

- Planet labels the usable data masks "(in beta)". Its public docs describe neither the values of `nodata_pixels` nor the cloud and cirrus mask algorithms.
- 20 of the 276 items have `quality_category` `test`. Planet's [TanagerScene page](https://docs.planet.com/data/imagery/tanager/item-types/tanagerscene/) says an image is "test" quality when it fails one of "sun altitude greater than or equal to 10 degrees, off nadir view angle less than 20 degrees, and saturated pixels fewer than 20%".
- Planet's methane quicklook (`ortho_ql_ch4`) is, in its own asset description, "not quantitative".
- The basic stores are not on a map grid. Their pixel positions come from the latitude and longitude arrays, so a reader cannot select a pixel by coordinate with `sel` alone. The [agent guide](AGENTS.md) shows how.
- The Zarr stores follow most of Portolan's draft [Zarr profile](https://github.com/portolan-sdi/portolan-spec/blob/main/specs/incubating/zarr.md), but not all of it. Their full-resolution inner chunks are 64 pixels on a side, below the profile's suggested 256, to keep a pixel spectrum to a read of a few megabytes; the overview levels use chunks of 256, or the whole level side where a level is smaller. The profile counts the coarsest level's chunks over the spatial extent; with one band per chunk, each 8x level is one or two chunks per band. The profile is incubating and is not part of Portolan conformance yet.
- Planet's scene footprints are its own. This mirror did not recompute them from the valid pixels.

## Contact

Questions about this mirror go to [nissim@radiant.earth](mailto:nissim@radiant.earth) or the [issue tracker](https://github.com/portolan-mirrors/planet-tanager-core-imagery/issues). Questions about the data itself go to [Planet](https://www.planet.com/contact-sales/).
