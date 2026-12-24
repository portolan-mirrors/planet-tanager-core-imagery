"""Measure the HDF5 assets of the crawled STAC with HEAD requests.

Reads work/source/ (tools/crawl_source.py) and writes work/hdf5_sizes.csv with one row per
(collection, item, asset): collection, item, asset, href, bytes, and each file's ETag and size
to work/upstream_heads.json. Prints totals per asset key
and per collection, and the size of the unique files, since a scene filed in two collections
lists the same HDF5 twice.

Usage: measure_hdf5.py [--use-heads]
"""
import collections
import csv
import json
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from upstream import WORK, load_heads, sweep, write_heads  # noqa: E402


def main():
    use_heads = "--use-heads" in sys.argv[1:]  # reuse tools/sync.py's sweep, the run's snapshot
    rows = []
    for f in sorted((WORK / "source").glob("*/*.json")):
        if f.name == "collection.json":
            continue
        it = json.loads(f.read_text())
        for key, a in sorted(it["assets"].items()):
            if a.get("type") == "application/x-hdf5":
                rows.append((it["collection"], it["id"], key, a["href"]))
    # A scene filed in two collections lists the same file twice: HEAD each file once.
    unique = sorted({r[3] for r in rows})
    if use_heads:
        saved = load_heads()
        missing = [h for h in unique if h not in saved]
        if missing:
            raise SystemExit(f"{len(missing)} files are not in work/upstream_heads.json, e.g. {missing[0]}")
        heads = {h: saved[h] for h in unique}
    else:
        heads = sweep(unique)
        # The ETags let tools/convert_all.py notice a file Planet replaced behind the same href.
        write_heads({**load_heads(), **heads})
    size = {h: v["size"] for h, v in heads.items()}
    out = [(*r, size[r[3]]) for r in rows]
    with open(WORK / "hdf5_sizes.csv", "w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["collection", "item", "asset", "href", "bytes"])
        w.writerows(out)
    by_key, by_col = collections.Counter(), collections.Counter()
    for c, _i, k, _h, b in out:
        by_key[k] += b
        by_col[c] += b
    for k, b in sorted(by_key.items()):
        print(f"{k}: {b / 1e9:.1f} GB")
    for c, b in sorted(by_col.items()):
        print(f"{c}: {b / 1e9:.1f} GB")
    unique = {h: b for _c, _i, _k, h, b in out}
    print(f"{len(out)} listed, {len(unique)} unique files, {sum(unique.values()) / 1e9:.1f} GB unique")
    return 0


if __name__ == "__main__":
    sys.exit(main())
