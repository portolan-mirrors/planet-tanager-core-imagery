"""Add an overview pyramid to a converted Tanager Zarr store, in place.

Portolan's incubating Zarr profile (specs/incubating/zarr.md, "Overviews") asks a store whose
finest level needs more than 4 chunks to carry a pyramid in the `layout` form of the
zarr-conventions multiscales convention (UUID d35379db-88df-4056-af3a-620245f8e347), with
`spatial:transform` (affine grids) and `spatial:shape` on every layout entry, levels stepping by
2, and a coarsest level of at most 4 chunks.

What this adds to a store whose spectral cube is `toa_radiance` or `surface_reflectance`:
  * groups `overview_2x`, `overview_4x` and `overview_8x`, each holding that cube averaged over
    2x2, 4x4 and 8x8 blocks of full-resolution pixels. The average skips the fill value -9999
    (and NaN); a block with no valid pixel is -9999. Each level is the exact mean of the
    full-resolution pixels it covers, computed from block sums and counts. Edge blocks that
    run past the grid average the pixels that exist.
  * on every level: the `wavelength` dimension coordinate and the `fwhm` coordinate (and
    `good_wavelengths` in a reflectance store); for an ortho store `x`/`y` pixel-centre
    coordinates and the CF `spatial_ref`; for a basic swath store `latitude`/`longitude`
    averaged the same way (a swath crossing the antimeridian is not handled).
  * level chunks of (1, 256, 256), one band per chunk for band-map rendering, in shards of
    (8, full height, full width): the profile's 256-1024 chunk range and its shard limit of 8
    along the band dimension.
  * the root `multiscales` attribute, an array-based layout whose level 0 is the existing
    full-resolution cube, unchanged in place and in chunking, so a pixel spectrum still reads
    54 inner chunks. As the spatial convention requires with a layout, `spatial:transform` and
    `spatial:shape` move from the root attributes to the layout entries; the full-resolution
    gridded arrays carry them as array attributes, and each level group carries its own.
Then the store's metadata is consolidated again. Rerunning on a pyramided store does nothing.

Usage: pyramid.py STORE.zarr [STORE.zarr ...]
"""
import json
import pathlib
import shutil
import sys
import warnings

import numpy as np
import xarray as xr
import zarr
from zarr.codecs import BloscCodec

CUBES = ("surface_reflectance", "toa_radiance")
FACTORS = (2, 4, 8)
FILL = -9999.0
BAND_BATCH = 8
CHUNK = 256
COMPRESSOR = BloscCodec(cname="zstd", clevel=5, shuffle="bitshuffle")
MULTISCALES_CONV = {
    "schema_url": "https://raw.githubusercontent.com/zarr-conventions/multiscales/refs/tags/v0.1/schema.json",
    "spec_url": "https://github.com/zarr-conventions/multiscales/blob/v0.1/README.md",
    "uuid": "d35379db-88df-4056-af3a-620245f8e347",
    "name": "multiscales",
    "description": "Multiscale layout of zarr datasets",
}


def level_name(f):
    return f"overview_{f}x"


def block_sums(a, f):
    """Sum and count of the valid values of a (..., ny, nx) array over f x f blocks."""
    *lead, ny, nx = a.shape
    py, px = -ny % f, -nx % f
    valid = np.isfinite(a) & (a != FILL)
    v = np.where(valid, a, 0).astype(np.float64)
    c = valid.astype(np.int32)
    if py or px:
        pad = [(0, 0)] * len(lead) + [(0, py), (0, px)]
        v, c = np.pad(v, pad), np.pad(c, pad)
    shp = (*lead, (ny + py) // f, f, (nx + px) // f, f)
    return v.reshape(shp).sum(axis=(-3, -1)), c.reshape(shp).sum(axis=(-3, -1))


def mean_of(s, c):
    with np.errstate(invalid="ignore", divide="ignore"):
        return np.where(c > 0, s / np.maximum(c, 1), FILL).astype(np.float32)


def add_pyramid(path):
    path = pathlib.Path(path)
    root = zarr.open_group(str(path), mode="r+")
    if "multiscales" in root.attrs:
        return None
    cube = next(n for n in CUBES if n in root)
    src = root[cube]
    nb, ny, nx = src.shape
    attrs = dict(root.attrs)
    ortho = attrs.get("spatial:transform_type", "affine") != "lookup"
    ydim, xdim = attrs["spatial:dimensions"]
    shapes = {f: (-(-ny // f), -(-nx // f)) for f in FACTORS}
    out = {f: np.full((nb, *shapes[f]), FILL, np.float32) for f in FACTORS}
    for b0 in range(0, nb, BAND_BATCH):
        a = src[b0:b0 + BAND_BATCH]
        s1, c1 = block_sums(a, 2)
        out[2][b0:b0 + BAND_BATCH] = mean_of(s1, c1)
        s, c = s1, c1
        for f in FACTORS[1:]:
            s, c = block_sums_counts(s, c, 2)
            out[f][b0:b0 + BAND_BATCH] = mean_of(s, c)

    # Per-array metadata, not the consolidated copy, so attribute fixes made just before count.
    full = xr.open_zarr(str(path), consolidated=False, mask_and_scale=False)

    def plain(da):  # a coordinate copied without its encoding attributes
        return (da.dims, da.values, {k: v for k, v in da.attrs.items()
                                     if k != "_FillValue" and not k.startswith("spatial:")})

    band_coords = {k: plain(full[k]) for k in ("wavelength", "fwhm", "good_wavelengths") if k in full.coords}
    t0 = attrs.get("spatial:transform")
    layout = [{"asset": cube, "transform": {"scale": [1.0, 1.0], "translation": [0.0, 0.0]},
               "spatial:shape": [ny, nx]}]
    if ortho:
        layout[0]["spatial:transform"] = t0
    for prev, f in zip((1, *FACTORS[:-1]), FACTORS):
        lny, lnx = shapes[f]
        coords = dict(band_coords)
        gattrs = {"title": f"{attrs.get('title', '')}: {f}x overview",
                  "zarr_conventions": [c for c in attrs["zarr_conventions"] if c["name"] in ("spatial", "proj")],
                  "spatial:dimensions": [ydim, xdim], "spatial:shape": [lny, lnx],
                  "proj:code": attrs["proj:code"], "license": attrs.get("license"),
                  "attribution": attrs.get("attribution")}
        entry = {"asset": f"{level_name(f)}/{cube}",
                 "derived_from": cube if prev == 1 else f"{level_name(prev)}/{cube}",
                 "transform": {"scale": [2.0, 2.0], "translation": [0.0, 0.0]},
                 "spatial:shape": [lny, lnx], "resampling_method": "average"}
        if ortho:
            rx, _, x0, _, ry, y0 = t0
            tf = [rx * f, 0.0, x0, 0.0, ry * f, y0]
            coords["x"] = ("x", (x0 + rx * f * (np.arange(lnx) + 0.5)), plain(full["x"])[2])
            coords["y"] = ("y", (y0 + ry * f * (np.arange(lny) + 0.5)), plain(full["y"])[2])
            dims_, val, ref = plain(full["spatial_ref"])
            coords["spatial_ref"] = (dims_, val, {**ref, "GeoTransform": f"{x0} {rx * f} 0 {y0} 0 {ry * f}"})
            gattrs.update({"spatial:transform": tf, "spatial:registration": "pixel"})
            entry["spatial:transform"] = tf
        else:
            gattrs["spatial:transform_type"] = "lookup"
            for k in ("latitude", "longitude"):
                arr = full[k].values
                s, c = block_sums(arr, f)
                coords[k] = ((ydim, xdim), mean_of(s, c).astype(arr.dtype), plain(full[k])[2])
        vattrs = {k: v for k, v in full[cube].attrs.items()
                  if k not in ("_FillValue", "coordinates") and not k.startswith("spatial:")}
        vattrs["long_name"] = f"{cube} averaged over {f}x{f} full-resolution pixels (fill value skipped)"
        ds = xr.Dataset({cube: ((full[cube].dims), out[f], vattrs)}, coords=coords, attrs=gattrs)
        enc = {cube: {"chunks": (1, min(CHUNK, lny), min(CHUNK, lnx)),
                      "shards": (BAND_BATCH, -(-lny // CHUNK) * CHUNK if lny > CHUNK else lny,
                                 -(-lnx // CHUNK) * CHUNK if lnx > CHUNK else lnx),
                      "compressors": [COMPRESSOR], "_FillValue": FILL, "fill_value": FILL}}
        for k in ("latitude", "longitude"):
            if k in ds:
                enc[k] = {"compressors": [COMPRESSOR], "_FillValue": FILL, "fill_value": FILL}
        with warnings.catch_warnings():
            warnings.filterwarnings("ignore", message="Consolidated metadata")
            ds.to_zarr(str(path), group=level_name(f), mode="w", zarr_format=3, encoding=enc, consolidated=False)
        layout.append(entry)

    # Check the levels before the root declares them: the multiscales attribute is the marker
    # that a pyramid is complete, so a failed check leaves a store that a rerun rebuilds.
    zarr.consolidate_metadata(str(path))
    check(path, cube, out)
    # Root: the layout replaces the root spatial:transform and spatial:shape, which the
    # full-resolution gridded arrays now carry themselves.
    root = zarr.open_group(str(path), mode="r+")
    for name, arr in root.arrays():
        dims = arr.metadata.dimension_names or ()
        if tuple(dims[-2:]) == (ydim, xdim):
            extra = {"spatial:shape": [ny, nx]}
            if ortho:
                extra["spatial:transform"] = t0
            arr.attrs.update(extra)
    new = dict(root.attrs)
    new.pop("spatial:transform", None)
    new.pop("spatial:shape", None)
    new["zarr_conventions"] = [*attrs["zarr_conventions"], MULTISCALES_CONV]
    new["multiscales"] = {"layout": layout, "resampling_method": "average"}
    root.attrs.put(new)
    zarr.consolidate_metadata(str(path))
    return [{"level": level_name(f), "shape": [nb, *shapes[f]]} for f in FACTORS]


def repair(path):
    """Bring a store pyramided by an earlier version of this tool up to date: each ortho level's
    spatial_ref GeoTransform at that level's pixel size, and the level copies of
    good_wavelengths with the root's long_name. Returns True when it changed anything."""
    root = zarr.open_group(str(path), mode="r+", use_consolidated=False)
    layout = root.attrs["multiscales"]["layout"]
    changed = False
    gw = root["good_wavelengths"].attrs.get("long_name") if "good_wavelengths" in root else None
    for entry in layout[1:]:
        grp = root[entry["asset"].split("/")[0]]
        t = entry.get("spatial:transform")
        if t and "spatial_ref" in grp:
            want = f"{t[2]} {t[0]} 0 {t[5]} 0 {t[4]}"
            if grp["spatial_ref"].attrs.get("GeoTransform") != want:
                grp["spatial_ref"].attrs["GeoTransform"] = want
                changed = True
        if gw and "good_wavelengths" in grp and grp["good_wavelengths"].attrs.get("long_name") != gw:
            grp["good_wavelengths"].attrs["long_name"] = gw
            changed = True
        # The level cube takes its grid from its group and the layout, never from level 0.
        for _n, arr in grp.arrays():
            stale = [k for k in arr.attrs if k.startswith("spatial:")]
            if stale:
                for k in stale:
                    del arr.attrs[k]
                changed = True
    # Always consolidate: an interrupted earlier repair may have fixed arrays but not the root.
    zarr.consolidate_metadata(str(path))
    return changed


def unpyramid(path):
    """Undo add_pyramid on a local store: drop the level groups and restore the root
    attributes, so the pyramid can be built and checked again from scratch."""
    root = zarr.open_group(str(path), mode="r+", use_consolidated=False)
    for name in [n for n, _ in root.groups() if n.startswith("overview_")]:
        shutil.rmtree(pathlib.Path(path) / name)
    for _n, arr in root.arrays():
        for k in [k for k in arr.attrs if k.startswith("spatial:")]:
            del arr.attrs[k]
    attrs = dict(root.attrs)
    ms = attrs.pop("multiscales", None)
    if ms:
        first = ms["layout"][0]
        attrs["spatial:shape"] = first["spatial:shape"]
        if "spatial:transform" in first:
            attrs["spatial:transform"] = first["spatial:transform"]
        attrs["zarr_conventions"] = [c for c in attrs["zarr_conventions"] if c["name"] != "multiscales"]
        root.attrs.put(attrs)
    zarr.consolidate_metadata(str(path))


def block_sums_counts(s, c, f):
    """Aggregate block sums and counts by a further f x f."""
    *lead, ny, nx = s.shape
    py, px = -ny % f, -nx % f
    if py or px:
        pad = [(0, 0)] * len(lead) + [(0, py), (0, px)]
        s, c = np.pad(s, pad), np.pad(c, pad)
    shp = (*lead, (ny + py) // f, f, (nx + px) // f, f)
    return s.reshape(shp).sum(axis=(-3, -1)), c.reshape(shp).sum(axis=(-3, -1))


def check(path, cube, out):
    """Each level reads back as written, and its centre pixel equals the mean of the level-0
    block it covers."""
    full = xr.open_zarr(str(path), consolidated=True, mask_and_scale=False)
    for f in FACTORS:
        lv = xr.open_zarr(str(path), group=level_name(f), consolidated=True, mask_and_scale=False)
        assert lv[cube].shape == out[f].shape, (f, lv[cube].shape)
        assert "wavelength" in lv.coords and "fwhm" in lv.coords
        _, ly, lx = out[f].shape
        iy, ix = ly // 2, lx // 2
        got = lv[cube][:, iy, ix].values
        np.testing.assert_array_equal(got, out[f][:, iy, ix])
        blk = full[cube][:, iy * f:(iy + 1) * f, ix * f:(ix + 1) * f].values.astype(np.float64)
        ok = np.isfinite(blk) & (blk != FILL)
        with np.errstate(invalid="ignore", divide="ignore"):
            want = np.where(ok.any(axis=(1, 2)), np.where(ok, blk, 0).sum(axis=(1, 2)) / np.maximum(ok.sum(axis=(1, 2)), 1), FILL)
        np.testing.assert_allclose(got, want.astype(np.float32), rtol=1e-5, atol=1e-6)


def store_size(path):
    files = [p for p in pathlib.Path(path).rglob("*") if p.is_file()]
    return len(files), sum(p.stat().st_size for p in files)


def main(argv):
    for p in argv:
        levels = add_pyramid(p)
        n, b = store_size(p)
        print(json.dumps({"store": p, "levels": levels, "objects": n, "bytes": b}))
    return 0


if __name__ == "__main__":
    if len(sys.argv) < 2:
        raise SystemExit(__doc__)
    sys.exit(main(sys.argv[1:]))
