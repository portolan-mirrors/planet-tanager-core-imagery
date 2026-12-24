"""Convert one Planet Tanager HDFEOS5 file (radiance or surface reflectance) to a Zarr v3 store.

Usage: convert_zarr.py SRC.h5 DST.zarr --item ITEM_ID --asset ASSET_KEY --href SOURCE_URL

Layout of the output store (one group, xarray-readable):
  * the spectral cube (toa_radiance, or surface_reflectance and surface_reflectance_uncertainty)
    has dims (wavelength, y, x) for ortho grids or (wavelength, along_track, cross_track) for basic
    swaths. Inner chunks are (8, 64, 64); shards are (8, full height, full width), so a pixel
    spectrum reads 54 small inner chunks and a single-band map reads one shard.
  * wavelength (nm) is the dimension coordinate; fwhm (nm), good_wavelengths (SR only) and
    applied_radiometric_coefficients (radiance only) are coordinates along it.
  * the per-pixel 2D fields (masks, angles, path length, AOD, water vapour, time) keep their names.
  * ortho stores carry x/y pixel-centre coordinates, a CF spatial_ref variable and the
    zarr-conventions spatial + proj attributes with an affine spatial:transform.
  * basic stores carry the 2D latitude/longitude geolocation arrays as coordinates and declare
    spatial:transform_type "lookup" with proj:code EPSG:4326.
  * an overview pyramid: tools/pyramid.py adds overview_2x, overview_4x and overview_8x groups
    of the spectral cube and the multiscales layout before the store is moved into place.
Values are copied unchanged as float32; the HDF5 fill value -9999 becomes the Zarr fill value and
the CF _FillValue, so xarray reads it as NaN.
"""
import argparse
import json
import os
import pathlib
import re
import shutil
import sys
import uuid
import warnings

import h5py
import numpy as np
import xarray as xr
from pyproj import CRS
from zarr.codecs import BloscCodec

SPATIAL_CONV = {
    "schema_url": "https://raw.githubusercontent.com/zarr-conventions/spatial/refs/tags/v0.1/schema.json",
    "spec_url": "https://github.com/zarr-conventions/spatial/blob/v0.1/README.md",
    "uuid": "689b58e2-cf7b-45e0-9fff-9cfc0883d6b4",
    "name": "spatial",
    "description": "Spatial coordinate information",
}
PROJ_CONV = {
    "schema_url": "https://raw.githubusercontent.com/zarr-conventions/proj/refs/tags/v0.1/schema.json",
    "spec_url": "https://github.com/zarr-conventions/proj/blob/v0.1/README.md",
    "uuid": "f17cb550-5864-4468-aeb7-f3180cfb622f",
    "name": "proj",
    "description": "Coordinate reference system information for geospatial data",
}
# Planet's attribution, prefaced with "Adapted from" as Planet asks for adapted material; the
# conversion itself is described in `history`. {year} is the year of capture.
ATTRIBUTION = ("Adapted from Tanager STAC Data, available at www.planet.com/data/stac "
               "\u00a9 {year} Planet Labs PBC. All Rights Reserved")
FILL = -9999.0
BAND_CHUNK, XY_CHUNK = 8, 64
CUBES = ("toa_radiance", "surface_reflectance", "surface_reflectance_uncertainty")
COMPRESSOR = BloscCodec(cname="zstd", clevel=5, shuffle="bitshuffle")


def _attr(v):
    if isinstance(v, bytes):
        return v.decode()
    if isinstance(v, np.ndarray):
        return v.tolist()
    if isinstance(v, np.generic):
        return v.item()
    return v


def _units(a):
    u = a.get("Unit")
    return _attr(u) if u is not None else None


def build(src, item_id, asset_key, href):
    f = h5py.File(src, "r")
    if "HDFEOS/GRIDS/HYP" in f:
        kind, grp = "ortho", f["HDFEOS/GRIDS/HYP"]
        ydim, xdim = "y", "x"
    elif "HDFEOS/SWATHS/HYP" in f:
        kind, grp = "basic", f["HDFEOS/SWATHS/HYP"]
        ydim, xdim = "along_track", "cross_track"
    else:
        raise SystemExit(f"{src}: no HDFEOS HYP grid or swath")
    fields = grp["Data Fields"]
    cube_names = [n for n in CUBES if n in fields]
    if not cube_names:
        raise SystemExit(f"{src}: no spectral cube")
    ref = fields[cube_names[0]]
    wl = np.asarray(ref.attrs["wavelengths"], dtype="float32")
    nb, ny, nx = ref.shape
    assert wl.shape == (nb,), (wl.shape, nb)

    coords = {
        "wavelength": ("wavelength", wl, {"units": "nm", "long_name": "band centre wavelength"}),
    }
    if "fwhm" in ref.attrs:
        coords["fwhm"] = ("wavelength", np.asarray(ref.attrs["fwhm"], "float32"),
                          {"units": "nm", "long_name": "band full width at half maximum"})
    if "good_wavelengths" in ref.attrs:
        coords["good_wavelengths"] = ("wavelength", np.asarray(ref.attrs["good_wavelengths"], "uint8"),
                                      {"long_name": "Planet's good_wavelengths flag from the HDF5 attribute of the same name "
                                       "(1 = good); Planet does not document the criterion"})
    if "applied_radiometric_coefficients" in ref.attrs:
        coords["applied_radiometric_coefficients"] = (
            "wavelength", np.asarray(ref.attrs["applied_radiometric_coefficients"], "float32"),
            {"units": _attr(ref.attrs.get("applied_radiometric_coefficients_units", "")),
             "long_name": "radiometric coefficients Planet applied to produce the radiance"})

    data_vars = {}
    for name in fields:
        d = fields[name]
        attrs = {}
        u = _units(d.attrs)
        if u and u not in ("UTC", "Unitless"):
            attrs["units"] = u
        dims = ("wavelength", ydim, xdim) if d.ndim == 3 else (ydim, xdim)
        arr = d[...]
        enc = {"compressors": [COMPRESSOR]}
        fv = d.attrs.get("_FillValue")
        if fv is not None:
            enc["_FillValue"] = np.asarray(fv).astype(arr.dtype).item()
            # Zarr's own fill_value is the same sentinel, so readers that take nodata from
            # it (GDAL) agree with CF readers, and an omitted chunk means that sentinel.
            enc["fill_value"] = enc["_FillValue"]
        if name == "time":
            attrs["units"] = "seconds since 1970-01-01T00:00:00Z"
            attrs["long_name"] = "pixel acquisition time (UTC)"
        if d.ndim == 3:
            enc["chunks"] = (BAND_CHUNK, XY_CHUNK, XY_CHUNK)
            enc["shards"] = (BAND_CHUNK, -(-ny // XY_CHUNK) * XY_CHUNK, -(-nx // XY_CHUNK) * XY_CHUNK)
        else:
            enc["chunks"] = (min(ny, 512), min(nx, 512))
        valid = arr[arr != enc["_FillValue"]] if "_FillValue" in enc else arr.ravel()
        stats = ({"minimum": valid.min().item(), "maximum": valid.max().item()} if valid.size else None)
        del valid
        data_vars[name] = (dims, arr, attrs, enc, stats)

    gattrs = {
        "title": f"Tanager-1 scene {item_id}, {asset_key.replace('_', ' ')}",
        "source": href,
        "planet_item_id": item_id,
        "planet_asset": asset_key,
        "license": "CC-BY-4.0",
        "attribution": ATTRIBUTION.format(year=item_id[:4]),
        "history": "Converted from HDFEOS5 to Zarr v3 by tools/convert_zarr.py "
                   "(github.com/portolan-mirrors/planet-tanager-core-imagery); values unchanged.",
        "Conventions": "CF-1.10",
    }
    for k, v in grp.attrs.items():
        gattrs[f"hdf_{k}"] = _attr(v)

    if kind == "ortho":
        sm = f["HDFEOS INFORMATION/StructMetadata.0"][()].decode()
        ul = re.search(r"UpperLeftPointMtrs=\(([-\d.]+),([-\d.]+)\)", sm)
        lr = re.search(r"LowerRightMtrs=\(([-\d.]+),([-\d.]+)\)", sm)
        assert "PixelRegistration=HE5_HDFE_CORNER" in sm
        x0, y0 = float(ul.group(1)), float(ul.group(2))
        x1, y1 = float(lr.group(1)), float(lr.group(2))
        rx, ry = (x1 - x0) / nx, (y1 - y0) / ny
        epsg = int(_attr(grp.attrs["epsg_code"]))
        crs = CRS.from_epsg(epsg)
        coords["x"] = ("x", x0 + rx * (np.arange(nx) + 0.5), {"units": "m", "standard_name": "projection_x_coordinate"})
        coords["y"] = ("y", y0 + ry * (np.arange(ny) + 0.5), {"units": "m", "standard_name": "projection_y_coordinate"})
        cf = crs.to_cf()
        cf["GeoTransform"] = f"{x0} {rx} 0 {y0} 0 {ry}"
        coords["spatial_ref"] = ((), np.int32(0), cf)
        gattrs.update({
            "zarr_conventions": [SPATIAL_CONV, PROJ_CONV],
            "spatial:dimensions": ["y", "x"],
            "spatial:transform": [rx, 0.0, x0, 0.0, ry, y0],
            "spatial:shape": [ny, nx],
            "spatial:bbox": [min(x0, x1), min(y0, y1), max(x0, x1), max(y0, y1)],
            "spatial:registration": "pixel",
            "proj:code": f"EPSG:{epsg}",
        })
        grid_mapping = "spatial_ref"
    else:
        geo = grp["Geolocation Fields"]
        lat, lon = geo["Latitude"][...], geo["Longitude"][...]
        coords["latitude"] = ((ydim, xdim), lat, {"units": "degrees_north", "standard_name": "latitude"})
        coords["longitude"] = ((ydim, xdim), lon, {"units": "degrees_east", "standard_name": "longitude"})
        coords["line_time"] = ((ydim,), geo["Time"][...],
                               {"units": "seconds since 1970-01-01T00:00:00Z", "long_name": "acquisition time of each along-track line"})
        valid = (lat != FILL) & (lon != FILL)
        gattrs.update({
            "zarr_conventions": [SPATIAL_CONV, PROJ_CONV],
            "spatial:dimensions": [ydim, xdim],
            "spatial:transform_type": "lookup",
            "spatial:shape": [ny, nx],
            "spatial:bbox": [float(lon[valid].min()), float(lat[valid].min()),
                             float(lon[valid].max()), float(lat[valid].max())],
            "proj:code": "EPSG:4326",
            "geolocation": "Unprojected swath; pixel positions come from the latitude and longitude "
                           "coordinate arrays (WGS 84).",
        })
        for k, v in geo.attrs.items():
            gattrs[f"hdf_{k}"] = _attr(v)
        grid_mapping = None

    ds = xr.Dataset(coords={k: v for k, v in coords.items()})
    encoding = {}
    stats = {}
    for name, (dims, arr, attrs, enc, st) in data_vars.items():
        stats[name] = {"dtype": str(arr.dtype), "dims": list(dims), "shape": list(arr.shape),
                       "nodata": enc.get("_FillValue"), "units": attrs.get("units"), "statistics": st}
        ds[name] = xr.Variable(dims, arr, attrs)
        if grid_mapping:
            ds[name].attrs["grid_mapping"] = grid_mapping
        if kind == "basic":
            ds[name].attrs["coordinates"] = "latitude longitude"
        encoding[name] = enc
    for c in ("latitude", "longitude"):
        if c in ds:
            encoding[c] = {"chunks": (min(ny, 512), min(nx, 512)), "compressors": [COMPRESSOR],
                          "_FillValue": FILL, "fill_value": FILL}
    ds.attrs = gattrs
    f.close()
    meta = {"kind": kind, "variables": stats, "crs": gattrs["proj:code"],
            "wavelength": wl.tolist(),
            "fwhm": ds["fwhm"].values.tolist() if "fwhm" in ds else None,
            "spatial": {k: v for k, v in gattrs.items() if k.startswith("spatial:")}}
    return ds, encoding, meta


def is_zarr_store(path):
    """A directory (not a link) whose zarr.json is a file holding Zarr v3 group metadata, or
    an empty directory: the only things the converter may delete and replace."""
    if os.path.islink(path) or not os.path.isdir(path):
        return False
    if not os.listdir(path):
        return True
    meta = os.path.join(path, "zarr.json")
    if os.path.islink(meta) or not os.path.isfile(meta):
        return False
    try:
        with open(meta) as fh:
            doc = json.load(fh)
    except (OSError, ValueError):
        return False
    return isinstance(doc, dict) and doc.get("zarr_format") == 3 and doc.get("node_type") == "group"


def main(argv=None):
    p = argparse.ArgumentParser()
    p.add_argument("src")
    p.add_argument("dst")
    p.add_argument("--item", required=True)
    p.add_argument("--asset", required=True)
    p.add_argument("--href", required=True)
    p.add_argument("--source-etag", help="ETag of the HDF5 file, recorded in the store's attributes")
    p.add_argument("--conversion-id", help="id of this conversion (tools/convert_all.py names the store after it)")
    a = p.parse_args(argv)
    # A trailing slash would put the temporary store inside the destination, and only a
    # Zarr store (or nothing) may be replaced.
    a.dst = os.path.normpath(a.dst)
    if not a.dst.endswith(".zarr"):
        raise SystemExit(f"destination must end in .zarr: {a.dst}")
    tmp = a.dst + ".partial"
    for path in (a.dst, tmp):
        if os.path.lexists(path) and not is_zarr_store(path):
            raise SystemExit(f"{path} exists and is not a Zarr v3 store: not replacing it")
    ds, enc, meta = build(a.src, a.item, a.asset, a.href)
    # Which file version this store came from, and an id of this conversion: two stores are
    # the same store only if their root metadata match, which tools/upload_zarr.py relies on.
    if a.source_etag:
        ds.attrs["source_etag"] = a.source_etag
    ds.attrs["conversion_id"] = a.conversion_id or uuid.uuid4().hex
    if os.path.lexists(tmp):
        shutil.rmtree(tmp)
    warnings.filterwarnings("ignore", message="Consolidated metadata")
    ds.to_zarr(tmp, mode="w", zarr_format=3, encoding=enc, consolidated=True)
    # cheap guard: shapes and a spot value survive the round trip
    back = xr.open_zarr(tmp, consolidated=True, mask_and_scale=False)
    for v in ds.data_vars:
        assert back[v].shape == ds[v].shape, v
    cube = next(n for n in CUBES if n in ds)
    nb, ny, nx = ds[cube].shape
    np.testing.assert_array_equal(back[cube][:, ny // 2, nx // 2].values, ds[cube].values[:, ny // 2, nx // 2])
    # Overview pyramid (overview_2x/4x/8x groups and the multiscales layout); see pyramid.py.
    sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
    from pyramid import add_pyramid
    meta["levels"] = add_pyramid(tmp)
    if os.path.lexists(a.dst):
        shutil.rmtree(a.dst)  # raises if it cannot remove all of it, so nothing is mixed
    shutil.move(tmp, a.dst)
    files = [p for p in pathlib.Path(a.dst).rglob("*") if p.is_file()]
    meta.update({"dst": a.dst, "cube": cube, "shape": [nb, ny, nx], "objects": len(files),
                 "bytes": sum(p.stat().st_size for p in files)})
    print(json.dumps(meta))


if __name__ == "__main__":
    sys.exit(main())
