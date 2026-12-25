"""Draw the contact-sheet thumbnails of the collections listed in visuals.contact_sheets.

    .venv/bin/python tools/contact_sheet.py              # every collection in the list
    .venv/bin/python tools/contact_sheet.py snow-ice

A Tanager scene is about 25 km across, and most collections scatter their scenes over the
world, so a map of a whole collection shows dots. These thumbnails are instead a 3 by 2 grid of
six scenes: the centre square of each scene's true-colour image (the item asset `visual`,
tools/scene_visuals.py). The six are, of the scenes whose square is at least 95 % imaged, the ones with
the most contrast (the standard deviation of brightness over the square), preferring scenes
under 5 % cloud (Planet's cloud_percent), at six different places (centres at least 0.2
degrees apart) where the collection has six, repeating a place only where it has fewer. The choice is computed, so a rerun gives the same sheet unless a scene with more
contrast arrived.

Run after tools/scene_visuals.py, and before tools/build_visuals.py --file-meta-only, which
stamps the thumbnail's size and checksum. It writes catalog/<collection>/thumbnail.png, which
git tracks. Look at every image before you commit it. Needs rasterio and numpy.
"""
import argparse
import json
import pathlib
import sys
import warnings

import yaml

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
from build_visuals import visual_source  # noqa: E402

CAT = ROOT / "catalog"
CFG = yaml.safe_load((ROOT / "tools" / "catalog_config.yaml").read_text())
TILE = 330          # pixels per scene square
GUTTER = 8          # white between the squares and around the sheet
COLS, ROWS = 3, 2   # 1022 x 684 pixels, the browser card's 3:2
MIN_APART_DEG = 0.2
MAX_CLOUD = 5
MIN_IMAGED = 0.95   # share of the square inside the scene


def square(src):
    """The centre square of an image, TILE pixels a side, as (rgb, alpha), read from the
    image's overview level nearest the tile size."""
    import rasterio
    from rasterio.enums import Resampling
    from rasterio.windows import Window
    with rasterio.open(src) as ds:
        side = int(min(ds.width, ds.height) * 0.7)
        win = Window((ds.width - side) // 2, (ds.height - side) // 2, side, side)
        data = ds.read((1, 2, 3, 4), window=win, out_shape=(4, TILE, TILE), resampling=Resampling.average)
    return data[:3], data[3]


def centre(it):
    b = it["bbox"]
    return (b[0] + b[2]) / 2, (b[1] + b[3]) / 2


def pick(d, items):
    """The COLS * ROWS scenes to show: contrast, cloud and place as the docstring says."""
    import numpy as np
    scored = []
    for it in items:
        rgb, alpha = square(visual_source(d, it))
        if (alpha == 255).mean() < MIN_IMAGED:
            continue
        # A sliver of a rotated strip's corner may be outside the scene: white, like the gutter.
        rgb = np.where(alpha > 0, rgb, 255).astype(np.uint8)
        cloudy = it["properties"].get("cloud_percent", 100) > MAX_CLOUD
        scored.append((cloudy, -float(rgb.astype(np.float64).mean(axis=0).std()), it["id"], it, rgb))
    scored.sort(key=lambda s: s[:3])
    chosen = []
    for *_k, it, rgb in scored:
        c = centre(it)
        if all(abs(c[0] - o[0]) >= MIN_APART_DEG or abs(c[1] - o[1]) >= MIN_APART_DEG
               for o in (centre(x) for x, _ in chosen)):
            chosen.append((it, rgb))
        if len(chosen) == COLS * ROWS:
            break
    # Too few places (a collection of few scenes, some at one site): fill up with the next
    # scenes by the same order, places repeated.
    for *_k, it, rgb in scored:
        if len(chosen) == COLS * ROWS:
            break
        if all(it is not x for x, _ in chosen):
            chosen.append((it, rgb))
    return chosen


def sheet(cid):
    import numpy as np
    import rasterio
    d = CAT / cid
    col = json.loads((d / "collection.json").read_text())
    items = [json.loads((d / link["href"]).read_text()) for link in col["links"] if link["rel"] == "item"]
    lacking = [i["id"] for i in items if "visual" not in i["assets"]]
    if lacking:
        raise SystemExit(f"{cid}: {len(lacking)} items have no visual, e.g. {lacking[0]}: run tools/scene_visuals.py")
    chosen = pick(d, items)
    if len(chosen) < COLS * ROWS:
        raise SystemExit(f"{cid}: only {len(chosen)} scenes fill a square; take it out of visuals.contact_sheets")
    w = COLS * TILE + (COLS + 1) * GUTTER
    h = ROWS * TILE + (ROWS + 1) * GUTTER
    img = np.full((3, h, w), 255, np.uint8)
    for n, (_it, rgb) in enumerate(chosen):
        r, c = divmod(n, COLS)
        y, x = GUTTER + r * (TILE + GUTTER), GUTTER + c * (TILE + GUTTER)
        img[:, y:y + TILE, x:x + TILE] = rgb
    out = d / "thumbnail.png"
    with warnings.catch_warnings():
        # A PNG has no georeferencing, and needs none.
        warnings.simplefilter("ignore", rasterio.errors.NotGeoreferencedWarning)
        with rasterio.open(out, "w", driver="PNG", width=w, height=h, count=3, dtype="uint8") as dst:
            dst.write(img)
    out.with_suffix(".png.aux.xml").unlink(missing_ok=True)
    print(f"{cid}: {out.relative_to(ROOT)} from " + ", ".join(it["id"] for it, _ in chosen), flush=True)
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("collections", nargs="*")
    a = ap.parse_args()
    listed = CFG["visuals"]["contact_sheets"]
    for cid in a.collections or listed:
        if cid not in listed:
            raise SystemExit(f"{cid} has a map thumbnail (tools/thumbnails.sh)")
        sheet(cid)
    return 0


if __name__ == "__main__":
    sys.exit(main())
