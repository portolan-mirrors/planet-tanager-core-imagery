"""Measure the HDF5 assets of the crawled STAC with HEAD requests.

Reads work/source/ (tools/crawl_source.py) and writes work/hdf5_sizes.csv with one row per
(collection, item, asset): collection, item, asset, href, bytes. Prints totals per asset key
and per collection, and the size of the unique files, since a scene filed in two collections
lists the same HDF5 twice.

Usage: measure_hdf5.py
"""
import collections
import concurrent.futures as cf
import csv
import json
import pathlib
import sys
import urllib.request

WORK = pathlib.Path(__file__).resolve().parent.parent / "work"


def head(row):
    req = urllib.request.Request(row[3], method="HEAD")
    with urllib.request.urlopen(req, timeout=60) as resp:
        return (*row, int(resp.headers["Content-Length"]))


def main():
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
    with cf.ThreadPoolExecutor(16) as ex:
        size = dict(zip(unique, ex.map(lambda h: head((None, None, None, h))[4], unique)))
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
