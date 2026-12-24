"""Download every unique Tanager HDF5 asset, convert it to Zarr v3, and record a manifest.

Reads work/hdf5_sizes.csv (from tools/measure_hdf5.py). For each unique HDF5 href:
  1. download it to $SCRATCH/h5/ (curl, resumable),
  2. run tools/convert_zarr.py into $SCRATCH/zarr/data/<item>/<item>_<product>.zarr,
  3. append the converter's JSON summary to work/zarr_manifest.jsonl,
  4. delete the HDF5.
Rerunning skips hrefs already in the manifest whose store exists locally or is listed in
work/zarr_uploaded.txt. Upload is a separate step
(tools/upload_zarr.py), so conversion does not depend on Source Cooperative credentials.

Usage: convert_all.py [--workers N] [--only COLLECTION] [--limit N]
"""
import argparse
import concurrent.futures as cf
import csv
import hashlib
import json
import os
import pathlib
import subprocess
import sys
import threading

ROOT = pathlib.Path(__file__).resolve().parent.parent
SCRATCH = pathlib.Path(os.environ.get("TANAGER_SCRATCH", "/scratch/tanager"))
MANIFEST = ROOT / "work" / "zarr_manifest.jsonl"
UPLOADED = ROOT / "work" / "zarr_uploaded.txt"
CHECKSUMS = ROOT / "work" / "upstream_checksums.jsonl"
# The project venv when there is one (local), else this interpreter (CI).
PY = ROOT / ".venv" / "bin" / "python"
if not PY.exists():
    PY = pathlib.Path(sys.executable)
LOCK = threading.Lock()


def product(asset_key):
    return asset_key.removesuffix("_hdf5")


def zarr_rel(item, asset_key):
    return f"data/{item}/{item}_{product(asset_key)}.zarr"


def done_hrefs():
    if not MANIFEST.exists():
        return set()
    uploaded = set(UPLOADED.read_text().split()) if UPLOADED.exists() else set()
    # Only the latest row for each store path describes what is there now.
    latest = {}
    for line in MANIFEST.read_text().splitlines():
        r = json.loads(line)
        latest[r["rel"]] = r
    return {r["href"] for r in latest.values()
            if (SCRATCH / "zarr" / r["rel"]).exists() or r["rel"] in uploaded}


def job(row):
    item, key, href, size = row["item"], row["asset"], row["href"], int(row["bytes"])
    h5 = SCRATCH / "h5" / href.rsplit("/", 1)[1]
    rel = zarr_rel(item, key)
    dst = SCRATCH / "zarr" / rel
    dst.parent.mkdir(parents=True, exist_ok=True)
    h5.parent.mkdir(parents=True, exist_ok=True)
    for attempt in range(3):
        subprocess.run(["curl", "-sSf", "--retry", "5", "-C", "-", "-o", str(h5), href], check=False)
        if h5.exists() and h5.stat().st_size == size:
            break
        h5.unlink(missing_ok=True)
    else:
        raise RuntimeError(f"download failed: {href}")
    # The file is on disk anyway: record its checksum so checksum_upstream.py need not
    # stream it a second time.
    digest = hashlib.sha256()
    with h5.open("rb") as fh:
        while chunk := fh.read(8 << 20):
            digest.update(chunk)
    with LOCK, CHECKSUMS.open("a") as fh:
        fh.write(json.dumps({"href": href, "size": size, "checksum": "1220" + digest.hexdigest()}) + "\n")
    res = subprocess.run([str(PY), "-I", str(ROOT / "tools" / "convert_zarr.py"), str(h5), str(dst),
                          "--item", item, "--asset", key, "--href", href],
                         capture_output=True, text=True)
    if res.returncode:
        raise RuntimeError(f"convert failed {href}: {res.stderr[-2000:]}")
    meta = json.loads(res.stdout.strip().splitlines()[-1])
    meta.update({"item": item, "asset": key, "href": href, "source_bytes": size, "rel": rel})
    with LOCK:
        with MANIFEST.open("a") as fh:
            fh.write(json.dumps(meta) + "\n")
        # A reconversion (Planet replaced the file behind an existing scene and product) must
        # be uploaded again, so forget that this path was uploaded.
        if UPLOADED.exists():
            kept = [r for r in UPLOADED.read_text().split() if r != rel]
            UPLOADED.write_text("".join(f"{r}\n" for r in kept))
    h5.unlink()
    return rel, meta["bytes"]


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--workers", type=int, default=5)
    p.add_argument("--only")
    p.add_argument("--limit", type=int)
    a = p.parse_args()
    rows, seen = [], set()
    for r in csv.DictReader((ROOT / "work" / "hdf5_sizes.csv").open()):
        if a.only and r["collection"] != a.only:
            continue
        if r["href"] in seen:
            continue
        seen.add(r["href"])
        rows.append(r)
    skip = done_hrefs()
    pending = [r for r in rows if r["href"] not in skip]
    todo = pending[: a.limit]
    print(f"{len(rows)} unique hdf5, {len(rows) - len(pending)} done, {len(todo)} to do", flush=True)
    fails = 0
    with cf.ThreadPoolExecutor(a.workers) as ex:
        futs = {ex.submit(job, r): r for r in todo}
        for i, f in enumerate(cf.as_completed(futs), 1):
            try:
                rel, b = f.result()
                print(f"[{i}/{len(todo)}] {rel} {b / 1e6:.0f} MB", flush=True)
            except Exception as e:  # noqa: BLE001 - report and continue
                fails += 1
                print(f"[{i}/{len(todo)}] FAIL {e}", flush=True)
    print(f"finished, {fails} failures", flush=True)
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
