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
import urllib.error
import urllib.request

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from publish import aws_session, load_config, s3_client, split_s3_uri  # noqa: E402
from upstream import latest, read_jsonl  # noqa: E402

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


def fetch_public(cfg, name):
    """Rows of a published manifest; none if it does not exist yet. Any other error stops the
    publish, so an unreadable bucket copy is never replaced by a partial local one."""
    try:
        with urllib.request.urlopen(f"{cfg['public_base']}/data/{name}", timeout=120) as r:
            return read_jsonl(r.read().decode())
    except urllib.error.HTTPError as e:
        if e.code != 404:
            raise
        return []


def merged(local_rows, bucket_rows, key):
    """One row per key: the latest by time stamp (tools/upstream.py), the bucket's on a tie,
    so a stale checkout never replaces a newer record. Input order is kept."""
    return list(latest(list(local_rows) + list(bucket_rows), key).values())


def publish_manifests(cfg, bucket, prefix):
    """Publish data/zarr_manifest.jsonl (only stores already uploaded, so a reader never sees a
    store that is not in the bucket) and data/upstream_checksums.jsonl, each merged with the
    bucket's copy. CI and tools/sync.py read both to rebuild the items."""
    done = set(DONE.read_text().split()) if DONE.exists() else set()
    mine = [r for r in read_jsonl(MANIFEST.read_text()) if r["rel"] in done]
    rows = merged(mine, fetch_public(cfg, "zarr_manifest.jsonl"), "rel")
    sums = merged(read_jsonl((ROOT / "work" / "upstream_checksums.jsonl").read_text()),
                  fetch_public(cfg, "upstream_checksums.jsonl"), "href")
    if not rows or not sums:
        raise SystemExit("an empty manifest: not publishing it")
    # Every store has an overview pyramid since 2026-12-24 and every conversion builds one: a
    # row without levels is from before, in a stale checkout, and must not replace one.
    flat = [r["rel"] for r in rows if not r.get("levels")]
    if flat:
        raise SystemExit(f"{len(flat)} manifest rows have no overview levels, e.g. {flat[0]}: "
                         "this checkout's manifest is stale; run tools/sync.py fetch")
    body = {"zarr_manifest.jsonl": "".join(json.dumps(r) + "\n" for r in rows),
            "upstream_checksums.jsonl": "".join(json.dumps(r) + "\n" for r in sums)}
    c = s3_client(aws_session(cfg), cfg)
    for name, text in body.items():
        c.put_object(Bucket=bucket, Key=f"{prefix}/data/{name}".lstrip("/"), Body=text.encode(),
                     ContentType="application/x-ndjson")
        print(f"published data/{name}", flush=True)


if __name__ == "__main__":
    sys.exit(main())
