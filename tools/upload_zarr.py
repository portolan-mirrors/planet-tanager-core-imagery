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

ROOT = pathlib.Path(__file__).resolve().parent.parent
SCRATCH = pathlib.Path(os.environ.get("TANAGER_SCRATCH", "/scratch/tanager"))
MANIFEST = ROOT / "work" / "zarr_manifest.jsonl"
DONE = ROOT / "work" / "zarr_uploaded.txt"


def content_type(name):
    return "application/json" if name.endswith(".json") else "application/octet-stream"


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
    rows = list({r["rel"]: r for r in map(json.loads, MANIFEST.read_text().splitlines())}.values())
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
            jobs = [(f, f"{key0}/{f.relative_to(store).as_posix()}") for f in files]
            try:
                list(ex.map(put, jobs))
                n, b = 0, 0
                for page in client().get_paginator("list_objects_v2").paginate(Bucket=bucket, Prefix=key0 + "/"):
                    for o in page.get("Contents", []):
                        n += 1
                        b += o["Size"]
                assert (n, b) == (r["objects"], r["bytes"]), (n, b, r["objects"], r["bytes"])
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


def publish_manifests(cfg, bucket, prefix):
    """Publish data/zarr_manifest.jsonl (only stores already uploaded, so a reader never sees a
    store that is not in the bucket) and data/upstream_checksums.jsonl. CI and tools/sync.py
    read both to rebuild the items."""
    done = set(DONE.read_text().split()) if DONE.exists() else set()
    # Merge with the bucket's manifest, so a checkout that holds only some stores never drops
    # the others' rows. A reconverted store appears twice locally; the last row is current.
    latest = {}
    try:
        with urllib.request.urlopen(f"{cfg['public_base']}/data/zarr_manifest.jsonl", timeout=120) as r:
            for line in r.read().decode().splitlines():
                latest[json.loads(line)["rel"]] = line
    except urllib.error.HTTPError as e:
        if e.code != 404:  # only a manifest that does not exist yet may be started afresh
            raise
    for line in MANIFEST.read_text().splitlines():
        rel = json.loads(line)["rel"]
        if rel in done:
            latest[rel] = line
    rows = list(latest.values())
    if not rows:
        raise SystemExit("no uploaded store to list: not publishing an empty manifest")
    # Checksums merge the same way: the bucket's rows, then this checkout's.
    sums = {}
    try:
        with urllib.request.urlopen(f"{cfg['public_base']}/data/upstream_checksums.jsonl", timeout=120) as r:
            for line in r.read().decode().splitlines():
                sums[json.loads(line)["href"]] = line
    except urllib.error.HTTPError as e:
        if e.code != 404:
            raise
    for line in (ROOT / "work" / "upstream_checksums.jsonl").read_text().splitlines():
        sums[json.loads(line)["href"]] = line
    body = {"zarr_manifest.jsonl": "\n".join(rows) + "\n",
            "upstream_checksums.jsonl": "\n".join(sums.values()) + "\n"}
    c = s3_client(aws_session(cfg), cfg)
    for name, text in body.items():
        c.put_object(Bucket=bucket, Key=f"{prefix}/data/{name}".lstrip("/"), Body=text.encode(),
                     ContentType="application/x-ndjson")
        print(f"published data/{name}", flush=True)


if __name__ == "__main__":
    sys.exit(main())
