"""Keep the mirror in step with Planet's Tanager STAC. Run by .github/workflows/sync.yml.

State lives in the bucket at data/sync_state.json, next to the Zarr manifest:
  probe        the ETag of Planet's catalog.json and of each collection.json at the last check
  collections  per Planet collection: `synced` (when it last changed) and the sha256 of each
               item's JSON at that time
  pending      true while new scenes are only partly converted

Commands:
  probe            10 HEAD requests. Prints changed=true when an ETag moved, a collection
                   appeared, or a conversion is pending. Writes it to $GITHUB_OUTPUT too.
  run [--confirm]  crawl Planet's STAC, hash every item, and find the collections whose items were
                   added, removed or edited. Without --confirm it prints what is due and why and
                   changes nothing. With it, it converts the new HDF5 files to Zarr (at most
                   --max-convert per run, one at a time, uploading and deleting each), records
                   the checksums of the new upstream assets, and once every new file is converted
                   rebuilds the catalog, re-renders the changed collections' visuals, runs the
                   gates and publishes. Unchanged collections keep their files and `updated`.
  init             write the state of work/source to work/sync_state.json as the new baseline.
                   Run it before tools/build_catalog.py in a manual rebuild, so collection
                   `updated` times match it.
  init --confirm   publish that baseline, after the rebuilt catalog is published.

A Planet collection this catalog does not list is reported, never added: a new theme needs a
review and an entry in tools/catalog_config.yaml first.
"""
import argparse
import datetime as dt
import hashlib
import json
import os
import pathlib
import shutil
import subprocess
import sys
import urllib.error
import urllib.parse
import urllib.request

import yaml

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
from publish import aws_session, load_config, s3_client, split_s3_uri  # noqa: E402

WORK = ROOT / "work"
SRC = WORK / "source"
STATE = WORK / "sync_state.json"
CFG = yaml.safe_load((ROOT / "tools" / "catalog_config.yaml").read_text())
PUB = CFG["public_base"]
PLANET = CFG["upstream_root"]
PY = sys.executable


def now():
    return dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def http_get(url):
    with urllib.request.urlopen(url, timeout=120) as r:
        return r.read()


def etag(url):
    req = urllib.request.Request(url, method="HEAD")
    with urllib.request.urlopen(req, timeout=60) as r:
        return r.headers.get("ETag")


def remote_state():
    try:
        return json.loads(http_get(f"{PUB}/data/sync_state.json"))
    except urllib.error.HTTPError as e:
        if e.code in (403, 404):
            return None
        raise


def put_state(state):
    cfg = load_config()
    bucket, prefix = split_s3_uri(cfg["write_prefix"])
    s3_client(aws_session(cfg), cfg).put_object(
        Bucket=bucket, Key=f"{prefix}/data/sync_state.json".lstrip("/"),
        Body=(json.dumps(state, indent=1, sort_keys=True) + "\n").encode(), ContentType="application/json")
    print("published data/sync_state.json", flush=True)


def probe_urls(state):
    return [PLANET] + sorted(u for u in state["probe"] if u != PLANET)


def current_probe(urls):
    """ETag per URL; None for a URL that no longer answers (a moved or removed collection)."""
    out = {}
    for u in urls:
        try:
            out[u] = etag(u)
        except (urllib.error.URLError, TimeoutError) as e:
            print(f"probe failed for {u}: {e}")
            out[u] = None
    return out


def git_behind(state):
    """Collections whose tracked collection.json is older than the published sync: a run
    published and then failed to commit. Commit its saved metadata before syncing again."""
    behind = []
    for pid, cc in CFG["collections"].items():
        f = ROOT / "catalog" / cc.get("id", pid) / "collection.json"
        rec = state["collections"].get(pid, {})
        if not f.exists() or (rec.get("synced") and json.loads(f.read_text()).get("updated") != rec["synced"]):
            behind.append(cc.get("id", pid))
    return behind


def item_hashes():
    """{planet collection: {item id: sha256 of the item JSON as Planet serves it}} from work/source."""
    out = {}
    for d in sorted(p for p in SRC.iterdir() if p.is_dir()):
        items = {}
        for f in sorted(d.glob("*.json")):
            if f.name == "collection.json":
                continue
            doc = json.loads(f.read_text())
            doc.pop("_source_href", None)
            items[doc["id"]] = hashlib.sha256(json.dumps(doc, sort_keys=True).encode()).hexdigest()
        out[d.name] = items
    return out


def collection_urls():
    cat = json.loads((SRC / "catalog.json").read_text())
    return [urllib.parse.urljoin(PLANET, link["href"]) for link in cat["links"] if link["rel"] == "child"]


def run(cmd, **kw):
    print("+", " ".join(map(str, cmd)), flush=True)
    subprocess.run(list(map(str, cmd)), check=True, cwd=ROOT, **kw)


def output(**kv):
    for k, v in kv.items():
        print(f"{k}={v}")
    if os.environ.get("GITHUB_OUTPUT"):
        with open(os.environ["GITHUB_OUTPUT"], "a") as fh:
            for k, v in kv.items():
                fh.write(f"{k}={v}\n")


def cmd_probe(_a):
    state = remote_state()
    if state is None:
        print("no sync state in the bucket: run `tools/sync.py init --confirm` after a full build")
        output(changed="true")
        return 0
    if state.get("pending"):
        print("a conversion is pending from the last run")
        output(changed="true")
        return 0
    behind = git_behind(state)
    if behind:
        raise SystemExit(f"git is behind the bucket for {', '.join(behind)}: a run published and did not "
                         "commit. Apply that run's sync-patch artifact to main, then rerun.")
    seen = current_probe(probe_urls(state))
    # A URL that does not answer HEAD counts as moved every time, so it never hides a change.
    moved = [u for u, e in seen.items() if e is None or state["probe"].get(u) != e]
    for u in moved:
        print(f"ETag moved: {u}")
    output(changed="true" if moved else "false")
    return 0


def diff(state, hashes):
    """Collections whose items changed, as {planet id: reason}, and Planet collections we do not list."""
    due = {}
    for pid in CFG["collections"]:
        old = state["collections"].get(pid, {}).get("items", {})
        new = hashes.get(pid, {})
        added = sorted(set(new) - set(old))
        removed = sorted(set(old) - set(new))
        edited = sorted(i for i in set(old) & set(new) if old[i] != new[i])
        if added or removed or edited:
            due[pid] = f"{len(added)} added, {len(removed)} removed, {len(edited)} edited " \
                       f"({', '.join((added + removed + edited)[:5])})"
    unlisted = sorted(set(hashes) - set(CFG["collections"]))
    return due, unlisted


def fetch_work_files():
    """Take the manifest and checksums from the bucket, which lists only uploaded stores, so the
    upload ledger is exactly its paths. A local manifest with stores the bucket does not list
    (converted here, not yet uploaded) stops the run: upload them first."""
    WORK.mkdir(exist_ok=True)
    remote = http_get(f"{PUB}/data/zarr_manifest.jsonl").decode()
    rels = {json.loads(line)["rel"] for line in remote.splitlines()}
    local = WORK / "zarr_manifest.jsonl"
    if local.exists():
        extra = {json.loads(line)["rel"] for line in local.read_text().splitlines()} - rels
        if extra:
            raise SystemExit(f"{len(extra)} local stores are not in the bucket manifest: run "
                             "tools/upload_zarr.py --confirm --manifests first (it merges with the bucket's)")
    local.write_text(remote)
    (WORK / "upstream_checksums.jsonl").write_bytes(http_get(f"{PUB}/data/upstream_checksums.jsonl"))
    (WORK / "zarr_uploaded.txt").write_text("".join(f"{r}\n" for r in sorted(rels)))


def unconverted():
    import csv
    have = {json.loads(line)["href"] for line in (WORK / "zarr_manifest.jsonl").read_text().splitlines()}
    return sorted({r["href"] for r in csv.DictReader((WORK / "hdf5_sizes.csv").open())} - have)


def cmd_run(a):
    state = remote_state()
    if state is None:
        raise SystemExit("no sync state in the bucket: run `tools/sync.py init --confirm` after a full build")
    behind = git_behind(state)
    if behind:
        raise SystemExit(f"git is behind the bucket for {', '.join(behind)}: apply the last run's "
                         "sync-patch artifact to main first")
    run([PY, "tools/crawl_source.py"])
    hashes = item_hashes()
    due, unlisted = diff(state, hashes)
    for pid in unlisted:
        print(f"NOTICE: Planet lists a collection this catalog does not: {pid}. Review it and add it to "
              "tools/catalog_config.yaml by hand. It is left out of this run.")
        shutil.rmtree(SRC / pid)  # nothing downstream may measure, convert or checksum it
    for pid, why in due.items():
        print(f"due: {pid}: {why}")
    if a.force:
        due = {pid: "forced" for pid in CFG["collections"]}
    probe = current_probe([PLANET] + collection_urls())
    output(due=",".join(CFG["collections"][p].get("id", p) for p in due) or "none")
    if not a.confirm:
        print("dry run: nothing converted or published")
        return 0
    if not due:
        state.update(probe=probe, last_check=now(), pending=False)
        put_state(state)
        print("nothing changed")
        return 0

    fetch_work_files()
    run([PY, "tools/measure_hdf5.py"])
    todo = unconverted()
    print(f"{len(todo)} HDF5 files to convert", flush=True)
    for _ in range(min(len(todo), a.max_convert)):
        run([PY, "tools/convert_all.py", "--workers", "1", "--limit", "1"])  # also checksums the HDF5
        run([PY, "tools/upload_zarr.py", "--confirm", "--delete-local", "--manifests"])
    left = unconverted()
    if left:
        state.update(pending=True, last_check=now())
        put_state(state)
        print(f"{len(left)} HDF5 files still to convert; the next run continues. Nothing else published.")
        output(published="false")
        return 0

    run([PY, "tools/checksum_upstream.py", "--workers", "8"])  # the new COGs and masks
    run([PY, "tools/upload_zarr.py", "--confirm", "--manifests"])
    stamp = now()
    for pid in due:
        state["collections"][pid] = {"synced": stamp, "items": hashes.get(pid, {})}
    state.update(probe=probe, last_check=stamp, pending=False)
    STATE.write_text(json.dumps(state, indent=1, sort_keys=True) + "\n")
    cids = [CFG["collections"][p].get("id", p) for p in due]
    run([PY, "tools/build_catalog.py"])
    only = [x for c in cids for x in ("--only", c)]
    run([PY, "tools/build_visuals.py", *only], env={**os.environ, "REBUILD_OVERVIEW": "1"})
    if os.environ.get("SKILL"):
        run(["bash", "tools/thumbnails.sh", *cids])
        run([PY, "tools/build_visuals.py", "--file-meta-only", *only])
    else:
        print("SKILL is unset: keeping the previous thumbnails", flush=True)
    run([PY, "tools/build_docs.py"])
    run([PY, "tests/run_all.py"], env={**os.environ, "CI_LIGHT": "1"})
    run([PY, "tools/publish.py", "--confirm"])
    put_state(state)
    output(published="true", collections=",".join(cids))
    return 0


def cmd_init(a):
    if a.confirm and STATE.exists():
        # Second half of a manual rebuild: publish the baseline written before the build.
        state = json.loads(STATE.read_text())
        if {p: r["items"] for p, r in state["collections"].items()} != {p: item_hashes().get(p, {}) for p in CFG["collections"]}:
            raise SystemExit("work/source changed since `sync.py init`: rerun init and the build")
        put_state(state)
        return 0
    hashes = item_hashes()
    probe = current_probe([PLANET] + collection_urls())
    old = (remote_state() or {}).get("collections", {})
    stamp = now()

    def synced(pid):
        # Keep a collection's time while its items are as last synced; a changed one is new now.
        rec = old.get(pid)
        if rec is None:
            return CFG["synced"]
        return rec["synced"] if rec.get("items") == hashes.get(pid, {}) else stamp

    state = {"probe": probe, "last_check": stamp, "pending": False,
             "collections": {pid: {"synced": synced(pid), "items": hashes.get(pid, {})}
                             for pid in CFG["collections"]}}
    STATE.write_text(json.dumps(state, indent=1, sort_keys=True) + "\n")
    print(f"wrote {STATE.relative_to(ROOT)}: {sum(map(len, hashes.values()))} items. Build and publish, "
          "then run `tools/sync.py init --confirm` to publish this baseline.")
    return 0


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("probe")
    r = sub.add_parser("run")
    r.add_argument("--confirm", action="store_true")
    r.add_argument("--force", action="store_true", help="rebuild the collections even if no item changed")
    r.add_argument("--max-convert", type=int, default=12, help="HDF5 files to convert in one run")
    i = sub.add_parser("init")
    i.add_argument("--confirm", action="store_true")
    a = ap.parse_args()
    return {"probe": cmd_probe, "run": cmd_run, "init": cmd_init}[a.cmd](a)


if __name__ == "__main__":
    sys.exit(main())
