#!/usr/bin/env python3
"""tools/pyramid.py on small synthetic stores: every overview value equals the fill-aware mean
of the full-resolution block it covers, including partial edge blocks, all-fill blocks, blocks
with unequal valid counts and a short last band batch; the layout and level metadata are right;
a second run changes nothing. Offline; needs numpy, xarray and zarr.

Run: python3 tests/test_pyramid.py
"""
import pathlib
import sys
import tempfile

import numpy as np
import xarray as xr
import zarr

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
from pyramid import FACTORS, FILL, add_pyramid, level_name  # noqa: E402

errors = []


def check(cond, msg):
    if not cond:
        errors.append(msg)


def expected(a, f):
    nb, ny, nx = a.shape
    out = np.full((nb, -(-ny // f), -(-nx // f)), FILL, np.float32)
    for i in range(out.shape[1]):
        for j in range(out.shape[2]):
            blk = a[:, i * f:(i + 1) * f, j * f:(j + 1) * f].astype(np.float64)
            ok = np.isfinite(blk) & (blk != FILL)
            for b in range(nb):
                if ok[b].any():
                    out[b, i, j] = blk[b][ok[b]].mean()
    return out


def make(path, ortho):
    rng = np.random.default_rng(7)
    nb, ny, nx = 11, 13, 19  # 11 bands: a short last batch of 3; odd sizes: partial edge blocks
    cube = rng.uniform(0, 1, (nb, ny, nx)).astype(np.float32)
    cube[:, 0:8, 0:8] = FILL          # one all-fill 8x8 block
    cube[2, 9, 3] = FILL              # unequal valid counts inside 2x2 and 4x4 blocks
    cube[5, 10:12, 12] = np.nan
    ydim, xdim = ("y", "x") if ortho else ("along_track", "cross_track")
    coords = {"wavelength": ("wavelength", np.linspace(400, 2400, nb).astype(np.float32), {"units": "nm"}),
              "fwhm": ("wavelength", np.full(nb, 5.5, np.float32), {"units": "nm"})}
    attrs = {"title": "synthetic", "spatial:dimensions": [ydim, xdim], "spatial:shape": [ny, nx],
             "zarr_conventions": [{"name": "spatial", "uuid": "689b58e2-cf7b-45e0-9fff-9cfc0883d6b4"},
                                  {"name": "proj", "uuid": "f17cb550-5864-4468-aeb7-f3180cfb622f"}]}
    if ortho:
        coords["x"] = ("x", 500000 + 30 * (np.arange(nx) + 0.5), {"units": "m"})
        coords["y"] = ("y", 4000000 - 30 * (np.arange(ny) + 0.5), {"units": "m"})
        coords["spatial_ref"] = ((), np.int32(0), {"GeoTransform": "500000.0 30.0 0 4000000.0 0 -30.0"})
        attrs.update({"spatial:transform": [30.0, 0.0, 500000.0, 0.0, -30.0, 4000000.0], "proj:code": "EPSG:32633",
                      "spatial:registration": "pixel"})
    else:
        lat = np.linspace(40, 41, ny)[:, None] + np.zeros((1, nx))
        lon = np.linspace(10, 11, nx)[None, :] + np.zeros((ny, 1))
        coords["latitude"] = ((ydim, xdim), lat, {"units": "degrees_north"})
        coords["longitude"] = ((ydim, xdim), lon, {"units": "degrees_east"})
        attrs.update({"spatial:transform_type": "lookup", "proj:code": "EPSG:4326"})
    ds = xr.Dataset({"toa_radiance": (("wavelength", ydim, xdim), cube, {"units": "W/(m^2 sr um)"}),
                     "nodata_pixels": ((ydim, xdim), np.zeros((ny, nx), np.uint8))}, coords=coords, attrs=attrs)
    ds.to_zarr(str(path), mode="w", zarr_format=3, consolidated=True,
               encoding={"toa_radiance": {"_FillValue": FILL, "chunks": (8, 8, 8)}})
    return cube


for ortho in (True, False):
    kind = "ortho" if ortho else "basic"
    with tempfile.TemporaryDirectory() as tmp:
        store = pathlib.Path(tmp) / f"{kind}.zarr"
        cube = make(store, ortho)
        levels = add_pyramid(store)
        check([lv["level"] for lv in levels] == [level_name(f) for f in FACTORS], f"{kind}: level names")
        root = zarr.open_group(str(store)).attrs
        layout = root["multiscales"]["layout"]
        check(len(layout) == 1 + len(FACTORS), f"{kind}: layout length")
        check("spatial:transform" not in root and "spatial:shape" not in root,
              f"{kind}: root keeps spatial:transform/shape beside a layout")
        check(layout[0]["asset"] == "toa_radiance", f"{kind}: level 0 is the full-resolution cube")
        for entry, f in zip(layout[1:], FACTORS):
            lv = xr.open_zarr(str(store), group=level_name(f), mask_and_scale=False)
            got = lv["toa_radiance"].values
            want = expected(cube, f)
            check(got.shape == want.shape, f"{kind} {f}x: shape {got.shape} != {want.shape}")
            if got.shape == want.shape:
                check(np.allclose(got, want, rtol=1e-6, atol=1e-6), f"{kind} {f}x: values differ from block means")
            check(entry["spatial:shape"] == list(want.shape[1:]), f"{kind} {f}x: layout spatial:shape")
            check(entry["transform"]["scale"] == [2.0, 2.0], f"{kind} {f}x: relative scale")
            check("wavelength" in lv.coords and "fwhm" in lv.coords, f"{kind} {f}x: band coordinates")
            arr = zarr.open_array(str(store / level_name(f) / "toa_radiance"), mode="r")
            check(arr.fill_value == FILL, f"{kind} {f}x: Zarr fill_value {arr.fill_value} is not the CF fill {FILL}")
            chunks = arr.chunks
            check(all(c == min(256, n) for c, n in zip(chunks[1:], arr.shape[1:])) and chunks[0] == 1,
                  f"{kind} {f}x: chunks {chunks} are not 1 band by min(256, side)")
            check(not [k for k in lv["toa_radiance"].attrs if k.startswith("spatial:")],
                  f"{kind} {f}x: the level cube carries level-0 spatial attributes")
            if ortho:
                t = entry["spatial:transform"]
                check(t == [30.0 * f, 0.0, 500000.0, 0.0, -30.0 * f, 4000000.0], f"{kind} {f}x: transform {t}")
                check(lv.attrs["spatial:transform"] == t, f"{kind} {f}x: group transform differs from layout")
                check(float(lv.x[0]) == 500000 + 15 * f, f"{kind} {f}x: x is not the pixel centre")
                check(lv["spatial_ref"].attrs["GeoTransform"] == f"500000.0 {30.0 * f} 0 4000000.0 0 {-30.0 * f}",
                      f"{kind} {f}x: GeoTransform {lv['spatial_ref'].attrs['GeoTransform']}")
            else:
                check("spatial:transform" not in entry, f"{kind} {f}x: lookup level has a transform")
                check(lv["latitude"].shape == want.shape[1:], f"{kind} {f}x: latitude shape")
        full = xr.open_zarr(str(store), mask_and_scale=False)
        # NaN is stored as the fill value; everything else is unchanged.
        np.testing.assert_array_equal(full["toa_radiance"].values, np.where(np.isnan(cube), FILL, cube))
        check(add_pyramid(store) is None, f"{kind}: a second run should do nothing")

for e in errors:
    print(f"error  {e}")
if errors:
    raise SystemExit(1)
print("OK: overview pyramids match fill-aware block means")
