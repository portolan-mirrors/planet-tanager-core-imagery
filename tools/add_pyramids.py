"""Add the overview pyramid to every store already converted and published, in place.

Stores converted before tools/convert_zarr.py called tools/pyramid.py have no pyramid. For each
store in work/zarr_manifest.jsonl that is not yet in work/pyramid_done.jsonl, this:
  1. applies the two metadata fixes of tools/patch_store_attrs.py to the local copy under
     $TANAGER_SCRATCH/zarr/ (the published copy already has them),
  2. runs tools/pyramid.py on the local copy (overview_2x/4x/8x groups, multiscales layout,
     consolidated metadata), in a process pool,
  3. uploads every object under the new level groups, then every changed zarr.json of the
     full-resolution arrays, then the root zarr.json last, so a reader never sees a layout
     that points at missing levels,
  4. lists the store in the bucket and checks its object count and bytes against the local
     copy, then records {rel, objects, bytes, levels} in work/pyramid_done.jsonl.
No chunk of the full-resolution arrays is rewritten or uploaded. When every store is done,
--finish writes the new counts, sizes and levels into work/zarr_manifest.jsonl; publish it with
tools/upload_zarr.py --confirm --manifests and rebuild the catalog, so file:size stays right.

Credentials: as tools/upload_zarr.py. Dry run unless --confirm.

Usage: add_pyramids.py [--confirm] [--workers 6] [--limit N] [--finish]
"""
import argparse
import concurrent.futures as cf
import json
import os
import pathlib
import sys
import threading

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
from publish import aws_session, load_config, s3_client, split_s3_uri  # noqa: E402
from upstream import latest, now, read_jsonl, stamp  # noqa: E402

SCRATCH = pathlib.Path(os.environ.get("TANAGER_SCRATCH", "/scratch/tanager"))
MANIFEST = ROOT / "work" / "zarr_manifest.jsonl"
DONE = ROOT / "work" / "pyramid_done.jsonl"
LOCK = threading.Lock()


def level0_listing(cfg, rel, local):
    """Every full-resolution object: (path, size) for a chunk, (path, None) for a zarr.json,
    whose size differs where only the bucket copy had its attributes patched."""
    if local:
        store = SCRATCH / "zarr" / rel
        return {(f.relative_to(store).as_posix(), None if f.name == "zarr.json" else f.stat().st_size)
                for f in store.rglob("*")
                if f.is_file() and not f.relative_to(store).parts[0].startswith("overview_")}
    bucket, prefix = split_s3_uri(cfg["write_prefix"])
    key0 = f"{prefix}/{rel}/".lstrip("/")
    out = set()
    c = s3_client(aws_session(cfg), cfg)
    for page in c.get_paginator("list_objects_v2").paginate(Bucket=bucket, Prefix=key0):
        for o in page.get("Contents", []):
            k = o["Key"][len(key0):]
            if not k.startswith("overview_"):
                out.add((k, None if k.endswith("zarr.json") else o["Size"]))
    return out


def prepare(rel, item, objects, full_upload):
    """Runs in a worker process: local metadata fixes, then the pyramid. Returns the mode of
    upload the store needs: "full" for a new pyramid, "json" for metadata repairs only."""
    import zarr
    from convert_zarr import ATTRIBUTION
    from patch_store_attrs import GOOD_LONG_NAME
    from pyramid import add_pyramid, repair, store_size, unpyramid
    path = SCRATCH / "zarr" / rel
    if not full_upload:
        # A repair re-sends metadata computed from the local copy, so that copy must be the
        # bucket's exactly: every object, levels included, by name and size.
        from fix_fill_values import listing_local, listing_remote
        cfg = load_config()
        bucket, prefix = split_s3_uri(cfg["write_prefix"])
        remote = listing_remote(s3_client(aws_session(cfg), cfg), bucket, f"{prefix}/{rel}".lstrip("/"))
        if listing_local(path) != remote:
            raise RuntimeError(f"{rel}: local copy differs from the bucket's; not repairing it")
    if full_upload:
        # A store with no completion record is rebuilt from scratch, even if an interrupted or
        # older run left a pyramid behind, so its levels always pass today's check.
        unpyramid(path)
        # The local copy must hold exactly the bucket's full-resolution chunks: a missing or
        # misnamed one would read as fill values and be averaged into the overviews.
        cfg = load_config()
        if level0_listing(cfg, rel, True) != level0_listing(cfg, rel, False):
            raise RuntimeError(f"{rel}: local chunks differ from the bucket's")
    root = zarr.open_group(str(path), mode="r+", use_consolidated=False)
    mode = "full"
    if "multiscales" not in root.attrs:
        root.attrs["attribution"] = ATTRIBUTION.format(year=item[:4])
        if "good_wavelengths" in root:
            root["good_wavelengths"].attrs["long_name"] = GOOD_LONG_NAME
        levels = add_pyramid(path)
    else:
        # Pyramided locally already: a repair pass re-sends only metadata, while a store whose
        # earlier upload never completed (not in pyramid_done.jsonl) is sent in full.
        repair(path)
        levels = None
        mode = "full" if full_upload else "json"
    if levels is None:  # already pyramided locally: read the levels back
        levels = [{"level": e["asset"].split("/")[0], "shape": None}
                  for e in zarr.open_group(str(path)).attrs["multiscales"]["layout"][1:]]
        for lv in levels:
            arr = next(a for _n, a in zarr.open_group(str(path))[lv["level"]].arrays() if a.ndim == 3)
            lv["shape"] = list(arr.shape)
    n, b = store_size(path)
    return rel, levels, n, b, mode


def upload(client, bucket, prefix, rel, mode, workers=5):
    store = SCRATCH / "zarr" / rel
    key0 = f"{prefix}/{rel}".lstrip("/")
    files = [f for f in store.rglob("*") if f.is_file()]
    levels = [f for f in files if f.relative_to(store).parts[0].startswith("overview_")
              and (mode == "full" or f.name == "zarr.json")]
    arrays = [f for f in files if f.name == "zarr.json" and f not in levels and f.parent != store]
    root = [store / "zarr.json"]

    def put(f):
        ct = "application/json" if f.name.endswith(".json") else "application/octet-stream"
        client.upload_file(str(f), bucket, f"{key0}/{f.relative_to(store).as_posix()}", ExtraArgs={"ContentType": ct})

    with cf.ThreadPoolExecutor(workers) as ex:
        for batch in (levels, arrays, root):
            list(ex.map(put, batch))
    n = b = 0
    for page in client.get_paginator("list_objects_v2").paginate(Bucket=bucket, Prefix=key0 + "/"):
        for o in page.get("Contents", []):
            n += 1
            b += o["Size"]
    return n, b


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--confirm", action="store_true")
    p.add_argument("--workers", type=int, default=6)
    p.add_argument("--limit", type=int)
    p.add_argument("--finish", action="store_true")
    p.add_argument("--repair", action="store_true",
                   help="redo the stores already done: metadata repairs from tools/pyramid.py repair()")
    a = p.parse_args()
    # A one-off migration, finished on 2026-12-24: every store in the bucket has its pyramid,
    # and the converter builds one for every new store. Once the bucket says so it refuses
    # to run, so a stale checkout cannot rewrite the finished records.
    from upload_zarr import fetch_public
    published = latest(fetch_public(load_config(), "zarr_manifest.jsonl"), "rel")
    if published and all(r.get("levels") for r in published.values()):
        print("every published store has its overview pyramid: this migration is complete")
        return 0
    rows = latest(read_jsonl(MANIFEST.read_text()), "rel")
    done = {}
    if DONE.exists():
        for r in map(json.loads, DONE.read_text().splitlines()):
            done[r["rel"]] = r
    if a.finish:
        # The bucket's rows too: a newer revision published from another checkout wins.
        from upload_zarr import fetch_public
        bucket = latest(fetch_public(load_config(), "zarr_manifest.jsonl"), "rel")
        for rel, b in bucket.items():
            if rel not in rows or b == rows[rel]:
                continue
            if stamp(b) >= stamp(rows[rel]):  # revised in the bucket since (it wins a tie, as
                rows[rel] = b                 # in tools/upload_zarr.py's merge): take its row
            elif b.get("levels") and not rows[rel].get("levels"):
                # A newer local row (an ETag adopted, say) of a store the bucket has finished:
                # keep the row, with the bucket's pyramid sizes.
                # Its revision time is the bucket row's, since the sizes are of that revision, so
                # a completion record newer than it still applies below.
                rows[rel] = {**rows[rel], "levels": b["levels"], "objects": b["objects"], "bytes": b["bytes"],
                             "revised": b.get("revised", "")}
        missing = sorted(rel for rel, r in rows.items() if rel not in done and not r.get("levels"))
        if missing:
            raise SystemExit(f"{len(missing)} stores have no pyramid yet, e.g. {missing[0]}")
        for rel, d in done.items():  # the last record of a store wins (a repair follows the first)
            newest = max(stamp(rows[rel])[1], stamp(bucket.get(rel, {}))[1])
            finished = rows[rel].get("levels") or bucket.get(rel, {}).get("levels")
            if finished and d.get("at", "") <= newest:
                # Finished already, and the row is newer than this record (a later migration,
                # such as tools/fix_fill_values.py, changed its sizes): keep the row.
                continue
            if (rows[rel]["objects"], rows[rel]["bytes"], rows[rel].get("levels")) != (d["objects"], d["bytes"], d["levels"]):
                # revised: the merge on publish (tools/upload_zarr.py) prefers this row to the bucket's
                rows[rel].update(objects=d["objects"], bytes=d["bytes"], levels=d["levels"], revised=d.get("at") or now())
        MANIFEST.write_text("".join(json.dumps(r) + "\n" for r in rows.values()))
        print(f"manifest updated for {len(done)} stores")
        return 0
    # A store the converter already pyramided (its manifest row has levels) needs nothing here.
    rows = {rel: r for rel, r in rows.items() if not r.get("levels") or rel in done}
    if a.repair:
        todo = [r for rel, r in sorted(rows.items()) if rel in done]
        done = {}
    else:
        todo = [r for rel, r in sorted(rows.items()) if rel not in done]
    missing_local = [r["rel"] for r in todo if not (SCRATCH / "zarr" / r["rel"]).exists()]
    if missing_local:
        raise SystemExit(f"{len(missing_local)} stores are not under {SCRATCH}/zarr, e.g. {missing_local[0]}")
    todo = todo[: a.limit]
    print(f"{len(rows)} stores, {len(done)} done, {len(todo)} to do", flush=True)
    if not a.confirm:
        return 0
    cfg = load_config()
    bucket, prefix = split_s3_uri(cfg["write_prefix"])
    session = aws_session(cfg)
    local = threading.local()

    def client():
        if not hasattr(local, "c"):
            local.c = s3_client(session, cfg)
        return local.c

    def ship(res):
        rel, levels, n, b, mode = res
        rn, rb = upload(client(), bucket, prefix, rel, mode)
        if (rn, rb) != (n, b):
            raise RuntimeError(f"{rel}: bucket has {rn} objects, {rb} bytes; local {n}, {b}")
        with LOCK, DONE.open("a") as fh:
            fh.write(json.dumps({"rel": rel, "objects": n, "bytes": b, "levels": levels, "at": now()}) + "\n")
        return rel, b

    fails = 0
    # Two uploads at a time with 5 threads each, plus one listing per worker, keeps the bucket
    # at about 16 parallel requests.
    with cf.ProcessPoolExecutor(a.workers) as pool, cf.ThreadPoolExecutor(2) as up:
        futs = [pool.submit(prepare, r["rel"], r["item"], r["objects"], not a.repair) for r in todo]
        ups = []
        for i, f in enumerate(cf.as_completed(futs), 1):
            try:
                ups.append(up.submit(ship, f.result()))
            except Exception as e:  # noqa: BLE001 - report, continue; rerun resumes
                fails += 1
                print(f"[{i}/{len(todo)}] FAIL pyramid: {e}", flush=True)
        for i, u in enumerate(cf.as_completed(ups), 1):
            try:
                rel, b = u.result()
                print(f"[{i}/{len(ups)}] {rel} {b / 1e6:.0f} MB", flush=True)
            except Exception as e:  # noqa: BLE001
                fails += 1
                print(f"[{i}/{len(ups)}] FAIL upload: {e}", flush=True)
    print(f"finished, {fails} failures", flush=True)
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
