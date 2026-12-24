"""One-off migration: make each array's Zarr fill_value equal its CF _FillValue.

The first conversions set only the CF attribute (-9999 for the float fields, 255 for the
uint8 masks), so Zarr's own fill_value stayed NaN or 0. CF readers such as xarray were right,
but a reader that takes nodata from fill_value (GDAL) would treat mask value 0 as nodata.
tools/convert_zarr.py and tools/pyramid.py now set both.

Per store, with its scratch copy under $TANAGER_SCRATCH/zarr:
  1. the local copy must list exactly the bucket's objects (names and sizes), unless an earlier
     run recorded its plan in work/fill_started.jsonl and stopped: that store is finished;
  2. a float array whose chunks are all stored gets the new fill_value in its zarr.json (no
     stored value changes, and no chunk is missing to read differently);
  3. any other array (the masks, whose all-zero chunks Zarr left out) is rewritten with the
     new fill_value and every chunk stored, so its values are unchanged;
  4. the root metadata is reconsolidated, the changed objects are uploaded (root last), the
     bucket listing must then equal the local one, and the manifest row gets the new object
     count, bytes and a `revised` time.

Usage: fix_fill_values.py [--confirm] [--workers 6] [--limit N]
       then: upload_zarr.py --confirm --manifests
"""
import argparse
import base64
import concurrent.futures as cf
import json
import math
import os
import pathlib
import sys
import threading

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from publish import aws_session, load_config, s3_client, split_s3_uri  # noqa: E402
from upstream import WORK, latest, now, read_jsonl  # noqa: E402

SCRATCH = pathlib.Path(os.environ.get("TANAGER_SCRATCH", "/scratch/tanager"))
MANIFEST = WORK / "zarr_manifest.jsonl"
DONE = WORK / "fill_fixed.jsonl"
STARTED = WORK / "fill_started.jsonl"  # the plan of a store, written before its copy changes
LOCK = threading.Lock()


def cf_fill(meta):
    """The CF _FillValue of an array's zarr.json as a number, or None (absent or NaN)."""
    import numpy as np
    v = meta.get("attributes", {}).get("_FillValue")
    if v is None:
        return None
    if isinstance(v, str):  # xarray stores float fill values as base64 little-endian bytes
        raw = base64.b64decode(v)
        v = float(np.frombuffer(raw, dtype="<f8" if len(raw) == 8 else "<f4")[0])
    if isinstance(v, float) and math.isnan(v):
        return None
    return v


def same(a, b):
    try:
        return float(a) == float(b)
    except (TypeError, ValueError):
        return False


def complete(store, rel_dir, meta):
    """Whether every chunk (or shard) of the array is stored."""
    shape = meta["shape"]
    grid = meta["chunk_grid"]["configuration"]["chunk_shape"]
    want = math.prod(math.ceil(s / c) for s, c in zip(shape, grid)) if shape else 1
    have = sum(1 for f in (store / rel_dir / "c").rglob("*") if f.is_file()) if (store / rel_dir / "c").exists() else 0
    return have == want


def listing_local(store):
    return {(f.relative_to(store).as_posix(), f.stat().st_size) for f in store.rglob("*") if f.is_file()}


def listing_remote(client, bucket, key0):
    out = set()
    for page in client.get_paginator("list_objects_v2").paginate(Bucket=bucket, Prefix=key0 + "/"):
        for o in page.get("Contents", []):
            out.add((o["Key"][len(key0) + 1:], o["Size"]))
    return out


def rewrite(store, rel_dir, fill):
    """Rewrite one array with a new fill_value and every chunk stored; values unchanged."""
    import numpy as np
    import zarr
    import shutil
    path = store / rel_dir
    new_path = path.with_name(path.name + ".fillfix")  # built aside, then swapped in
    if new_path.exists():
        shutil.rmtree(new_path)
    old = zarr.open_array(str(path), mode="r")
    data = old[...]
    kw = dict(shape=old.shape, dtype=old.dtype, chunks=old.chunks, shards=old.shards,
              filters=old.filters, compressors=old.compressors, serializer=old.serializer,
              fill_value=fill, attributes=dict(old.attrs), dimension_names=old.metadata.dimension_names,
              config={"write_empty_chunks": True})
    new = zarr.create_array(str(new_path), **kw)
    new[...] = data
    back = zarr.open_array(str(new_path), mode="r")[...]
    if not np.array_equal(back, data, equal_nan=True):
        raise RuntimeError(f"{rel_dir}: values changed in the rewrite")
    # Only a complete, checked copy replaces the original. An interruption before this
    # leaves the original whole (its old fill value, so a rerun redoes it); one between the
    # two steps leaves only the new copy, which finish_swaps() puts in place.
    old_path = path.with_name(path.name + ".fillold")
    path.rename(old_path)
    new_path.rename(path)
    shutil.rmtree(old_path)


def finish_swaps(store):
    """Complete a rewrite interrupted between moving the original aside and the new copy in."""
    import shutil
    for new_path in store.rglob("*.fillfix"):
        path = new_path.with_name(new_path.name.removesuffix(".fillfix"))
        old_path = path.with_name(path.name + ".fillold")
        if path.exists():  # the swap never started: the original is whole, drop the copy
            shutil.rmtree(new_path)
        elif old_path.exists():
            new_path.rename(path)
    for old_path in store.rglob("*.fillold"):
        path = old_path.with_name(old_path.name.removesuffix(".fillold"))
        if path.exists():
            shutil.rmtree(old_path)


def plan(store):
    """(arrays whose zarr.json is patched, arrays rewritten) for one store."""
    patched, rewritten = [], []
    for f in sorted(store.rglob("zarr.json")):
        meta = json.loads(f.read_text())
        if meta.get("node_type") != "array":
            continue
        want = cf_fill(meta)
        if want is None or same(meta["fill_value"], want):
            continue
        d = f.parent.relative_to(store).as_posix()
        if meta["data_type"].startswith("float") and complete(store, d, meta):
            patched.append(d)
        else:
            rewritten.append(d)
    return patched, rewritten


def fix(rel, resumed=None):
    """Runs in a worker process. Returns (rel, patched, rewritten), or (rel, None, None) if
    there is nothing to do. A store whose earlier run stopped part way (resumed: its recorded
    plan) is finished locally and its planned arrays are sent again."""
    import zarr
    store = SCRATCH / "zarr" / rel
    finish_swaps(store)
    patched, rewritten = plan(store)
    if resumed:
        patched = sorted(set(patched) | set(resumed["patched"]))
        rewritten = sorted(set(rewritten) | set(resumed["rewritten"]))
    if not patched and not rewritten:
        return rel, None, None
    with LOCK, STARTED.open("a") as fh:  # before anything changes, so a rerun can finish it
        fh.write(json.dumps({"rel": rel, "patched": patched, "rewritten": rewritten}) + "\n")
    for d in patched:
        f = store / d / "zarr.json"
        meta = json.loads(f.read_text())
        want = cf_fill(meta)
        if want is not None and not same(meta["fill_value"], want):
            meta["fill_value"] = float(want)
            f.write_text(json.dumps(meta, indent=2))
    for d in rewritten:
        meta = json.loads((store / d / "zarr.json").read_text())
        want = cf_fill(meta)
        if want is not None and not same(meta["fill_value"], want):
            rewrite(store, d, want)
    zarr.consolidate_metadata(str(store))
    return rel, patched, rewritten


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--confirm", action="store_true")
    p.add_argument("--workers", type=int, default=6)
    p.add_argument("--limit", type=int)
    a = p.parse_args()
    rows = list(latest(read_jsonl(MANIFEST.read_text()), "rel").values())
    done = {r["rel"] for r in read_jsonl(DONE.read_text())} if DONE.exists() else set()
    started = {r["rel"]: r for r in read_jsonl(STARTED.read_text())} if STARTED.exists() else {}
    todo = [r for r in rows if r["rel"] not in done][: a.limit]
    missing = [r["rel"] for r in todo if not (SCRATCH / "zarr" / r["rel"]).exists()]
    if missing:
        raise SystemExit(f"{len(missing)} stores are not under {SCRATCH}/zarr, e.g. {missing[0]}")
    print(f"{len(rows)} stores, {len(done)} done, {len(todo)} to do", flush=True)
    if not a.confirm:
        return 0
    cfg = load_config()
    bucket, prefix = split_s3_uri(cfg["write_prefix"])
    session = aws_session(cfg)
    local = threading.local()

    def client():
        if not hasattr(local, "c"):
            with LOCK:
                local.c = s3_client(session, cfg)
        return local.c

    def key0(rel):
        return f"{prefix}/{rel}".lstrip("/")

    # 1. every local copy must be the bucket's, before anything changes
    def check(rel):
        if rel in started:  # changed locally by a run that stopped: it is finished, not compared
            return rel
        if listing_local(SCRATCH / "zarr" / rel) != listing_remote(client(), bucket, key0(rel)):
            raise RuntimeError(f"{rel}: local copy differs from the bucket's")
        return rel
    fails = 0
    ok = []
    with cf.ThreadPoolExecutor(8) as ex:
        for f in cf.as_completed([ex.submit(check, r["rel"]) for r in todo]):
            try:
                ok.append(f.result())
            except Exception as e:  # noqa: BLE001
                fails += 1
                print("FAIL", e, flush=True)

    def ship(res):
        rel, patched, rewritten = res
        store = SCRATCH / "zarr" / rel
        if patched is not None:
            # Chunks first, then the arrays' metadata, the root's consolidated metadata last,
            # so a reader never sees new metadata over chunks that are not there yet.
            chunks = [f for d in rewritten for f in (store / d).rglob("*") if f.is_file() and f.name != "zarr.json"]
            metas = [store / d / "zarr.json" for d in sorted(set(patched) | set(rewritten))]
            for f in chunks + metas + [store / "zarr.json"]:
                ct = "application/json" if f.name.endswith(".json") else "application/octet-stream"
                client().upload_file(str(f), bucket, f"{key0(rel)}/{f.relative_to(store).as_posix()}",
                                     ExtraArgs={"ContentType": ct})
        here = listing_local(store)
        if here != listing_remote(client(), bucket, key0(rel)):
            raise RuntimeError(f"{rel}: bucket listing differs after the upload")
        rec = {"rel": rel, "objects": len(here), "bytes": sum(s for _n, s in here),
               "patched": patched or [], "rewritten": rewritten or []}
        with LOCK, DONE.open("a") as fh:
            fh.write(json.dumps(rec) + "\n")
        return rec

    with cf.ProcessPoolExecutor(a.workers) as pool, cf.ThreadPoolExecutor(2) as up:
        ups = []
        for f in cf.as_completed([pool.submit(fix, rel, started.get(rel)) for rel in ok]):
            try:
                ups.append(up.submit(ship, f.result()))
            except Exception as e:  # noqa: BLE001
                fails += 1
                print("FAIL fix", e, flush=True)
        for i, u in enumerate(cf.as_completed(ups), 1):
            try:
                rec = u.result()
                if i % 50 == 0:
                    print(i, rec["rel"], flush=True)
            except Exception as e:  # noqa: BLE001
                fails += 1
                print("FAIL upload", e, flush=True)
    # 4. record the new sizes in the manifest
    recs = {r["rel"]: r for r in read_jsonl(DONE.read_text())} if DONE.exists() else {}
    stamp = now()
    for r in rows:
        d = recs.get(r["rel"])
        if d and (r["objects"], r["bytes"]) != (d["objects"], d["bytes"]):
            r.update(objects=d["objects"], bytes=d["bytes"], revised=stamp)
    MANIFEST.write_text("".join(json.dumps(r) + "\n" for r in rows))
    print(f"finished, {fails} failures; {len(recs)} stores done", flush=True)
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
