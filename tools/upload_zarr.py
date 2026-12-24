"""Upload converted Zarr stores to the Source Cooperative product, then free the local copy.

Walks work/zarr_manifest.jsonl. For each store not yet marked uploaded, it puts every object
under $SCRATCH/zarr/<rel> to <write_prefix>/<rel>, checks that the remote object count and
total bytes equal the local ones, records the store in work/zarr_uploaded.txt, and (with
--delete-local) removes the local copy. Never deletes anything remote.

Credentials come from the AWS profile named in catalog.publish.yaml (Source Cooperative
credential_process). Dry run unless --confirm.

Usage: upload_zarr.py [--confirm] [--delete-local] [--workers 16] [--manifests]
"""
import argparse
import concurrent.futures as cf
import json
import os
import pathlib
import shutil
import sys
import threading

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from publish import aws_session, load_config, s3_client, split_s3_uri  # noqa: E402
from upstream import latest, read_jsonl, stamp, version_key  # noqa: E402

ROOT = pathlib.Path(__file__).resolve().parent.parent
SCRATCH = pathlib.Path(os.environ.get("TANAGER_SCRATCH", "/scratch/tanager"))
MANIFEST = ROOT / "work" / "zarr_manifest.jsonl"
DONE = ROOT / "work" / "zarr_uploaded.txt"


def content_type(name):
    return "application/json" if name.endswith(".json") else "application/octet-stream"


def remote_root(client, bucket, key):
    """The bytes of an object, or None if it does not exist."""
    try:
        return client.get_object(Bucket=bucket, Key=key)["Body"].read()
    except client.exceptions.NoSuchKey:
        return None
    except Exception as e:  # noqa: BLE001 - botocore raises ClientError 404 for some endpoints
        if getattr(e, "response", {}).get("Error", {}).get("Code") in ("404", "NoSuchKey"):
            return None
        raise


def verify(client, bucket, key0, row):
    """The bucket's object count and bytes under key0; raises unless they equal the row's."""
    n = b = 0
    for page in client.get_paginator("list_objects_v2").paginate(Bucket=bucket, Prefix=key0 + "/"):
        for o in page.get("Contents", []):
            n += 1
            b += o["Size"]
    if (n, b) != (row["objects"], row["bytes"]):
        raise RuntimeError(f"bucket has {n} objects, {b} bytes; manifest {row['objects']}, {row['bytes']}")
    return n, b


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--confirm", action="store_true")
    p.add_argument("--delete-local", action="store_true")
    p.add_argument("--workers", type=int, default=16)
    p.add_argument("--manifests", action="store_true",
                   help="also publish work/zarr_manifest.jsonl and work/upstream_checksums.jsonl to data/, "
                        "where CI reads them to rebuild the items")
    a = p.parse_args()
    cfg = load_config()
    bucket, prefix = split_s3_uri(cfg["write_prefix"])
    done = set(DONE.read_text().split()) if DONE.exists() else set()
    rows = list(latest(read_jsonl(MANIFEST.read_text()), "rel").values())
    todo = [r for r in rows if r["rel"] not in done and (SCRATCH / "zarr" / r["rel"]).exists()]
    print(f"{len(rows)} stores in manifest, {len(done)} uploaded, {len(todo)} to upload "
          f"({sum(r['bytes'] for r in todo) / 1e9:.1f} GB) to s3://{bucket}/{prefix}")
    if not a.confirm:
        return 0
    if not todo and a.manifests:
        publish_manifests(cfg, bucket, prefix)
        return 0
    session = aws_session(cfg)
    local = threading.local()

    def client():
        if not hasattr(local, "c"):
            with lock:
                local.c = s3_client(session, cfg)
        return local.c

    lock = threading.Lock()

    def put(args):
        path, key = args
        client().upload_file(str(path), bucket, key, ExtraArgs={"ContentType": content_type(path.name)})

    fails = 0
    with cf.ThreadPoolExecutor(a.workers) as ex:
        for i, r in enumerate(todo, 1):
            store = SCRATCH / "zarr" / r["rel"]
            files = [f for f in store.rglob("*") if f.is_file()]
            key0 = f"{prefix}/{r['rel']}".lstrip("/")
            root = store / "zarr.json"
            jobs = [(f, f"{key0}/{f.relative_to(store).as_posix()}") for f in files if f != root]
            try:
                # Never write into another store: a root zarr.json already in the bucket must be
                # this store's own (from an interrupted upload of it). The root goes last, so a
                # store is only readable once all its objects are there.
                theirs = remote_root(client(), bucket, f"{key0}/zarr.json")
                if theirs is not None and theirs != root.read_bytes():
                    raise RuntimeError(f"the bucket holds a different store at {r['rel']}: not overwriting it")
                list(ex.map(put, jobs))
                put((root, f"{key0}/zarr.json"))
                n, b = verify(client(), bucket, key0, r)
            except Exception as e:  # noqa: BLE001 - report and move on; rerun resumes
                fails += 1
                print(f"[{i}/{len(todo)}] FAIL {r['rel']}: {e}", flush=True)
                continue
            with DONE.open("a") as fh:
                fh.write(r["rel"] + "\n")
            if a.delete_local:
                shutil.rmtree(store)
            print(f"[{i}/{len(todo)}] {r['rel']} {n} objects {b / 1e6:.0f} MB", flush=True)
    print(f"finished, {fails} failures")
    if a.manifests and not fails:
        publish_manifests(cfg, bucket, prefix)
    return 1 if fails else 0


def merged(local_rows, bucket_rows, key):
    """One row per key. The bucket's row stands unless this checkout has a strictly newer
    version of it (a later `converted` or `checked` time: a new conversion or checksum). A
    local revision of a row the bucket has never replaces it, so a stale checkout can only
    add records, never change published ones."""
    out = latest(bucket_rows, key)
    for k, r in latest(local_rows, key).items():
        if k not in out or stamp(r)[0] > stamp(out[k])[0]:
            out[k] = r
    return list(out.values())


def read_target(client, bucket, key):
    """(rows, ETag) of a manifest at the write destination itself (not public_base, which may
    serve another destination); ([], None) if it does not exist yet."""
    try:
        obj = client.get_object(Bucket=bucket, Key=key)
    except Exception as e:  # noqa: BLE001 - NoSuchKey or a 404 ClientError, by endpoint
        if getattr(e, "response", {}).get("Error", {}).get("Code") in ("404", "NoSuchKey"):
            return [], None
        raise
    return read_jsonl(obj["Body"].read().decode()), obj["ETag"]


def put_merged(client, bucket, key, local_rows, field, check=None, tries=8):
    """Merge local rows into the destination's manifest and write it only if nobody changed
    it since it was read (a conditional put on its ETag), else read and merge again. So two
    publishers at once never drop each other's records."""
    import time
    for attempt in range(tries):
        theirs, etag = read_target(client, bucket, key)
        rows = merged(local_rows, theirs, field)
        if check:
            check(rows, {r[field] for r in theirs})  # (field is "rel" for the store manifest)
        if not rows:
            raise SystemExit(f"an empty {key}: not publishing it")
        cond = {"IfMatch": etag} if etag else {"IfNoneMatch": "*"}
        try:
            client.put_object(Bucket=bucket, Key=key, Body="".join(json.dumps(r) + "\n" for r in rows).encode(),
                              ContentType="application/x-ndjson", **cond)
            return rows
        except Exception as e:  # noqa: BLE001
            if getattr(e, "response", {}).get("Error", {}).get("Code") not in ("PreconditionFailed", "412", "ConditionalRequestConflict"):
                raise
            time.sleep(1 + attempt)
    raise SystemExit(f"{key} kept changing while it was merged: try again")


def publish_manifests(cfg, bucket, prefix):
    """Publish data/zarr_manifest.jsonl (only stores already uploaded, so a reader never sees a
    store that is not in the bucket) and data/upstream_checksums.jsonl, each merged with the
    bucket's copy. CI and tools/sync.py read both to rebuild the items."""
    done = set(DONE.read_text().split()) if DONE.exists() else set()
    c = s3_client(aws_session(cfg), cfg)
    mine = [r for r in read_jsonl(MANIFEST.read_text()) if r["rel"] in done]

    def stores_there(rows, listed):
        # The upload ledger is this checkout's, not the destination's: every row the
        # destination does not list yet must be a store that is there, complete.
        for r in rows:
            if r["rel"] not in listed:
                verify(c, bucket, f"{prefix}/{r['rel']}".lstrip("/"), r)
        # Every conversion builds an overview pyramid: a row without levels is a bug.
        flat = [r["rel"] for r in rows if not r.get("levels")]
        if flat:
            raise SystemExit(f"{len(flat)} manifest rows have no overview levels, e.g. {flat[0]}")
    sums_key = f"{prefix}/data/upstream_checksums.jsonl".lstrip("/")
    man_key = f"{prefix}/data/zarr_manifest.jsonl".lstrip("/")
    # Rows from before checksums carried an ETag are superseded by the adopted ones.
    sums_local = [r for r in read_jsonl((ROOT / "work" / "upstream_checksums.jsonl").read_text()) if r.get("etag")]
    if not sums_local:
        raise SystemExit("work/upstream_checksums.jsonl is empty: not publishing")

    def consistent(rows, sums_rows):
        # Every store, current or not, must have the checksum of the version it came from.
        versions = {(r["href"], r.get("etag")) for r in sums_rows}
        bad = sorted(r["rel"] for r in rows if (r["href"], r.get("source_etag")) not in versions)
        if bad:
            raise SystemExit(f"{len(bad)} stores have no checksum of the version they came from, e.g. {bad[0]}")

    # Everything is read and checked before either manifest is written: the merged manifest
    # (its new stores verified at the destination) against the merged checksums. Then the
    # checksums go first, so a store is never listed without the checksum of its source.
    # The store manifest first: a store is published only after its checksum, so any store
    # in this read has its checksum in the later one.
    theirs_man, _ = read_target(c, bucket, man_key)
    theirs_sums, _ = read_target(c, bucket, sums_key)
    all_sums = merged(sums_local, theirs_sums, version_key)
    rows = merged(mine, theirs_man, "rel")
    if not rows or not all_sums:
        raise SystemExit("an empty manifest: not publishing it")
    stores_there(rows, {r["rel"] for r in theirs_man})
    consistent(rows, all_sums)
    # Checksums only ever gain versions, so the set written here stays valid for the stores
    # however other publishers interleave.
    put_merged(c, bucket, sums_key, sums_local, version_key)
    print("published data/upstream_checksums.jsonl", flush=True)

    def check(rows, listed):
        stores_there(rows, listed)
        consistent(rows, read_target(c, bucket, sums_key)[0])
    put_merged(c, bucket, man_key, mine, "rel", check)
    print("published data/zarr_manifest.jsonl", flush=True)


if __name__ == "__main__":
    sys.exit(main())
