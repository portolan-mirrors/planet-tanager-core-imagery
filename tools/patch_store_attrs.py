"""Rewrite two metadata attributes in already-published Zarr stores, without touching chunks.

Early conversions wrote (a) an `attribution` that put Planet's text before "Adapted from",
where Planet asks adapted material to begin with it, and (b) a `long_name` for
`good_wavelengths` that explained the flag, which Planet does not document. tools/convert_zarr.py
now writes both correctly; this tool brings the published stores in line. For each store in the
manifest it reads the root zarr.json (and good_wavelengths/zarr.json where present) over HTTPS,
replaces the two values in the attributes and in the consolidated metadata, and puts the file
back when it changed. Idempotent. Dry run unless --confirm.

With --confirm it then lists every patched store in the bucket and rewrites its `bytes` in
work/zarr_manifest.jsonl, since the JSON files changed length and file:size comes from there.
Publish the manifest afterwards with tools/upload_zarr.py --confirm --manifests.

Usage: patch_store_attrs.py [--confirm] [--workers 16]
"""
import argparse
import concurrent.futures as cf
import json
import pathlib
import sys
import urllib.error
import urllib.request

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
from convert_zarr import ATTRIBUTION  # noqa: E402
from publish import aws_session, load_config, s3_client, split_s3_uri  # noqa: E402
from upstream import latest, now, read_jsonl  # noqa: E402

GOOD_LONG_NAME = ("Planet's good_wavelengths flag from the HDF5 attribute of the same name (1 = good); "
                  "Planet does not document the criterion")


def fetch(url):
    try:
        with urllib.request.urlopen(url, timeout=60) as r:
            return json.load(r)
    except urllib.error.HTTPError as e:
        if e.code == 404:
            return None
        raise


def patch_root(doc, item):
    changed = False
    want = ATTRIBUTION.format(year=item[:4])
    if doc["attributes"].get("attribution") != want:
        doc["attributes"]["attribution"] = want
        changed = True
    gw = doc.get("consolidated_metadata", {}).get("metadata", {}).get("good_wavelengths")
    if gw and gw["attributes"].get("long_name") != GOOD_LONG_NAME:
        gw["attributes"]["long_name"] = GOOD_LONG_NAME
        changed = True
    return changed


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--confirm", action="store_true")
    p.add_argument("--workers", type=int, default=16)
    a = p.parse_args()
    cfg = load_config()
    bucket, prefix = split_s3_uri(cfg["write_prefix"])
    pub = cfg["public_base"]
    rows = latest(read_jsonl((ROOT / "work" / "zarr_manifest.jsonl").read_text()), "rel")
    client = s3_client(aws_session(cfg), cfg) if a.confirm else None

    def one(rel):
        out = []
        root = fetch(f"{pub}/{rel}/zarr.json")
        if patch_root(root, rows[rel]["item"]):
            out.append((f"{rel}/zarr.json", root))
        gw = fetch(f"{pub}/{rel}/good_wavelengths/zarr.json")
        if gw and gw["attributes"].get("long_name") != GOOD_LONG_NAME:
            gw["attributes"]["long_name"] = GOOD_LONG_NAME
            out.append((f"{rel}/good_wavelengths/zarr.json", gw))
        if client:
            for key, doc in out:
                client.put_object(Bucket=bucket, Key=f"{prefix}/{key}".lstrip("/"),
                                  Body=json.dumps(doc, indent=2).encode(), ContentType="application/json")
        return rel, len(out)

    n_files = n_stores = 0
    with cf.ThreadPoolExecutor(a.workers) as ex:
        for rel, n in ex.map(one, sorted(rows)):
            n_files += n
            n_stores += bool(n)
    verb = "patched" if a.confirm else "would patch"
    print(f"{verb} {n_files} files in {n_stores} of {len(rows)} stores")
    if a.confirm:
        resize(client, bucket, prefix, rows, a.workers)
    return 0


def resize(client, bucket, prefix, rows, workers):
    def listing(rel):
        n = b = 0
        for page in client.get_paginator("list_objects_v2").paginate(Bucket=bucket, Prefix=f"{prefix}/{rel}/".lstrip("/")):
            for o in page.get("Contents", []):
                n += 1
                b += o["Size"]
        return rel, n, b
    with cf.ThreadPoolExecutor(workers) as ex:
        sizes = {rel: (n, b) for rel, n, b in ex.map(listing, sorted(rows))}
    changed = 0
    # Only the current row of each store is checked and resized; a row a later one
    # supersedes describes a store as it was and is kept as it is.
    cur = latest(read_jsonl((ROOT / "work" / "zarr_manifest.jsonl").read_text()), "rel")
    stamp = now()
    for rel, r in cur.items():
        n, b = sizes.get(rel, (r["objects"], r["bytes"]))
        if n != r["objects"]:
            raise SystemExit(f"{rel}: {n} objects in the bucket, {r['objects']} in the manifest")
        if b != r["bytes"]:
            r.update(bytes=b, revised=stamp)  # revised: the merge on publish prefers this row
            changed += 1
    (ROOT / "work" / "zarr_manifest.jsonl").write_text("".join(json.dumps(r) + "\n" for r in cur.values()))
    print(f"updated bytes of {changed} manifest rows")


if __name__ == "__main__":
    sys.exit(main())
