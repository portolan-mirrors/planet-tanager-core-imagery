"""Draw the catalog icon: one Tanager surface-reflectance spectrum, coloured by wavelength.

Reads the published store of scene 20241004_081921_28_4001 and writes catalog/_assets/icon.png.
"""
import pathlib

import matplotlib
import numpy as np
import xarray as xr

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

URL = ("https://data.source.coop/portolan-mirrors/planet-tanager-core-imagery/data/"
       "20241004_081921_28_4001/20241004_081921_28_4001_ortho_sr.zarr")
OUT = pathlib.Path(__file__).resolve().parent.parent / "catalog" / "_assets" / "icon.png"

ds = xr.open_zarr(URL)
s = ds.surface_reflectance.isel(y=500, x=450).where(ds.good_wavelengths == 1).compute()
w = s.wavelength.values
fig = plt.figure(figsize=(2.56, 2.56), dpi=100)
ax = fig.add_axes([0, 0, 1, 1])
ax.set_facecolor("#14213d")
fig.patch.set_facecolor("#14213d")
cmap = plt.get_cmap("turbo")
v = s.values
for k in range(len(w) - 1):
    if np.isfinite(v[k]) and np.isfinite(v[k + 1]):
        ax.fill_between(w[k:k + 2], 0, v[k:k + 2], color=cmap((w[k] - 380) / 2120), linewidth=0)
ax.plot(w, v, color="white", linewidth=2.5)
ax.set_xlim(370, 2510)
ax.set_ylim(0, np.nanmax(v) * 1.15)
ax.axis("off")
fig.savefig(OUT, dpi=100, facecolor=fig.get_facecolor())
print(OUT, OUT.stat().st_size)
