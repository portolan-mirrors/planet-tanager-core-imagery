"""Download every unique Tanager HDF5 asset, convert it to Zarr v3, and record a manifest.

Reads work/hdf5_sizes.csv and work/upstream_heads.json (from tools/measure_hdf5.py). For each
unique HDF5 href:
  1. download it to $SCRATCH/h5/ (curl, resumable), checking that its ETag held throughout,
  2. run tools/convert_zarr.py into $SCRATCH/zarr/data/<item>/<item>_<product>.zarr,
  3. append the converter's JSON summary, with the file's `source_etag` and the `converted`
     time, to work/zarr_manifest.jsonl,
  4. delete the HDF5.
An href is done when its latest manifest row was converted from the file's current ETag and
its store exists locally or is listed in work/zarr_uploaded.txt. When Planet replaces a file
behind the same href, its ETag changes and it is converted again. Every new conversion has
its own store, `<item>_<product>.<id>.zarr`: a published store is never overwritten while
readers use it, and the catalog moves to the new one when it is rebuilt. Upload is a separate step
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
import shutil
import subprocess
import sys
import threading
import uuid
import urllib.error
import urllib.request

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from upstream import head, latest, load_heads, now, read_jsonl, retry  # noqa: E402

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


def manifest_rows():
    return read_jsonl(MANIFEST.read_text()) if MANIFEST.exists() else []


def published(rel):
    """Whether the bucket already holds a store at rel (its root zarr.json answers)."""
    from publish import load_config
    url = f"{load_config()['public_base']}/{rel}/zarr.json"
    try:
        retry(lambda: urllib.request.urlopen(urllib.request.Request(url, method="HEAD"), timeout=60).close())
        return True
    except urllib.error.HTTPError as e:
        if e.code in (403, 404):
            return False
        raise


def zarr_rel(item, asset_key, cid, used=frozenset(), taken=published):
    """The store path of a new conversion: `<item>_<product>.<id>.zarr`, with the first 12
    hex digits of its conversion id. Each conversion has its own path, so two checkouts or
    runs converting at once can never write into one store, and a path in this checkout's
    manifest or already in the bucket is refused as well. (The stores converted before
    2026-12-25 have the plain `<item>_<product>.zarr`.)"""
    rel = f"data/{item}/{item}_{product(asset_key)}.{cid[:12]}.zarr"
    if rel in used or taken(rel):
        raise RuntimeError(f"{rel} is in use: not converting into it")
    return rel


def is_current(row, heads, uploaded):
    """Whether a manifest row is a finished conversion of the file Planet serves now."""
    if row is None:
        return False
    if not ((SCRATCH / "zarr" / row["rel"]).exists() or row["rel"] in uploaded):
        return False
    h = heads.get(row["href"])
    return h is None or row.get("source_etag") == h["etag"]


def stale_hrefs(hrefs, rows=None, heads=None):
    """The hrefs that need a conversion: never converted, or replaced upstream since."""
    rows = manifest_rows() if rows is None else rows
    heads = load_heads() if heads is None else heads
    uploaded = set(UPLOADED.read_text().split()) if UPLOADED.exists() else set()
    cur = latest(rows, "href")
    return sorted(h for h in set(hrefs) if not is_current(cur.get(h), heads, uploaded))


def final_etag(headers):
    """The ETag of the last response in a curl header dump, or None if it has none."""
    blocks, cur = [], []
    for ln in headers.splitlines():
        if ln.startswith("HTTP/"):
            cur = []
            blocks.append(cur)
        elif cur is not None:
            cur.append(ln)
    if not blocks:
        return None
    tags = [ln.split(":", 1)[1].strip() for ln in blocks[-1] if ln.lower().startswith("etag:")]
    return tags[-1] if tags else None


def download(href, h5, expected=None):
    """Download href to h5 and return its ETag and size, retrying until the file's ETag is the
    same before and after, so the bytes are all from one version of the file. With expected
    (the ETag of the sync's sweep), a file that changed since the sweep fails the run."""
    for attempt in range(3):
        before = head(href)
        if expected and before["etag"] != expected:
            raise RuntimeError(f"{href} changed since the sweep ({expected} -> {before['etag']}): rerun later")
        h5.unlink(missing_ok=True)
        hdr = h5.with_name(h5.name + ".headers")
        res = subprocess.run(["curl", "-sSf", "--retry", "5", "-D", str(hdr), "-o", str(h5), href], check=False)
        # The transfer must succeed, and the ETag of the final response (the GET that
        # delivered the bytes), as well as the HEADs around it, must be the version expected.
        got = final_etag(hdr.read_text(errors="replace") if hdr.exists() else "")
        hdr.unlink(missing_ok=True)
        if (res.returncode == 0 and h5.exists() and h5.stat().st_size == before["size"]
                and got == before["etag"] and head(href)["etag"] == before["etag"]):
            return before
        h5.unlink(missing_ok=True)
    raise RuntimeError(f"download failed: {href}")


def job(row, rel, cid):
    href = row["href"]
    h5 = SCRATCH / "h5" / f"{cid}-{href.rsplit('/', 1)[1]}"  # this conversion's own download
    dst = SCRATCH / "zarr" / rel
    dst.parent.mkdir(parents=True, exist_ok=True)
    h5.parent.mkdir(parents=True, exist_ok=True)
    if dst.exists() or pathlib.Path(str(dst) + ".partial").exists():
        raise RuntimeError(f"{dst} already exists: not converting into it")
    done = False
    try:
        out = convert_one(row, rel, cid, h5, dst)
        done = True
        return out
    finally:
        if not done and dst.exists():  # converted but never recorded: nothing will use it
            shutil.rmtree(dst)
        # A failed job leaves neither its download nor a half-built store behind; a retry
        # has a new id and would never find them.
        h5.unlink(missing_ok=True)
        h5.with_name(h5.name + ".headers").unlink(missing_ok=True)
        partial = pathlib.Path(str(dst) + ".partial")
        if partial.exists():
            shutil.rmtree(partial)


def convert_one(row, rel, cid, h5, dst):
    item, key, href = row["item"], row["asset"], row["href"]
    src = download(href, h5, load_heads().get(href, {}).get("etag"))
    size = src["size"]
    # The file is on disk anyway: record its checksum so checksum_upstream.py need not
    # stream it a second time.
    digest = hashlib.sha256()
    with h5.open("rb") as fh:
        while chunk := fh.read(8 << 20):
            digest.update(chunk)
    with LOCK, CHECKSUMS.open("a") as fh:
        fh.write(json.dumps({"href": href, "size": size, "checksum": "1220" + digest.hexdigest(),
                             "etag": src["etag"], "checked": now()}) + "\n")
    res = subprocess.run([str(PY), "-I", str(ROOT / "tools" / "convert_zarr.py"), str(h5), str(dst),
                          "--item", item, "--asset", key, "--href", href, "--source-etag", src["etag"],
                          "--conversion-id", cid],
                         capture_output=True, text=True)
    if res.returncode:
        raise RuntimeError(f"convert failed {href}: {res.stderr[-2000:]}")
    meta = json.loads(res.stdout.strip().splitlines()[-1])
    meta.update({"item": item, "asset": key, "href": href, "source_bytes": size, "rel": rel,
                 "source_etag": src["etag"], "converted": now()})
    with LOCK, MANIFEST.open("a") as fh:
        fh.write(json.dumps(meta) + "\n")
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
    stale = set(stale_hrefs([r["href"] for r in rows]))
    pending = [r for r in rows if r["href"] in stale]
    todo = pending[: a.limit]
    used = {r["rel"] for r in manifest_rows()}
    rels = {}
    for r in todo:  # assigned up front, so parallel jobs never pick the same new path
        cid = uuid.uuid4().hex
        rels[r["href"]] = (zarr_rel(r["item"], r["asset"], cid, used), cid)
        used.add(rels[r["href"]][0])
    print(f"{len(rows)} unique hdf5, {len(rows) - len(pending)} done, {len(todo)} to do", flush=True)
    fails = 0
    with cf.ThreadPoolExecutor(a.workers) as ex:
        futs = {ex.submit(job, r, *rels[r["href"]]): r for r in todo}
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
