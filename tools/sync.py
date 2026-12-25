"""Keep the mirror in step with Planet's Tanager STAC. Run by .github/workflows/sync.yml.

State lives in the bucket at data/sync_state.json, next to the Zarr manifest:
  probe        the ETag of Planet's catalog.json and of each collection.json, as served to
               the crawl the state describes
  collections  per Planet collection: `synced` (when it last changed), the sha256 of each
               item's JSON at that time, and `item_updated`, when each item last changed
  pending      true while a run's work is unfinished: new scenes partly converted, or records
               published before the catalog was rebuilt
  pending_due  {planet collection: item ids} a run started on and did not finish; the next run
               takes them up even though the published records already show them as current

Commands:
  probe            10 HEAD requests and one read of data/visuals.jsonl. Prints changed=true when
                   an ETag moved, a collection appeared, a conversion is pending, or a listed
                   scene's map image is missing or of older render settings (a settings change
                   merged by hand). Writes it to $GITHUB_OUTPUT too.
  run [--confirm]  crawl Planet's STAC, hash every item, HEAD every file the items link, and find
                   the collections whose items were added, removed or edited, or whose files
                   have no record of the version Planet serves now: a file Planet replaced
                   behind the same href has a new ETag, and the published Zarr manifest and
                   checksums record the ETag each conversion and checksum was made from. Without --confirm it prints what is due and why and
                   changes nothing. With it, it converts the new and replaced HDF5 files to Zarr (at most
                   --max-convert per run, one at a time, uploading and deleting each), records
                   the checksums of the new upstream assets, and once every new file is converted
                   rebuilds the catalog, re-renders the changed collections' visuals, runs the
                   gates and publishes. Unchanged collections keep their files and `updated`.
  fetch            copy the bucket's Zarr manifest and checksums into work/, so a manual rebuild
                   on a new checkout converts and hashes only what the bucket lacks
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
import urllib.request

import yaml

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
from convert_all import stale_hrefs  # noqa: E402
from publish import aws_session, load_config, s3_client, split_s3_uri  # noqa: E402
from upstream import asset_hrefs, latest, out_of_date, read_jsonl, stamp, sweep, write_heads  # noqa: E402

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


def crawl_probe():
    """The ETags of the catalog and collection documents the last crawl saved, recorded by
    tools/crawl_source.py from the same responses, so they always describe that snapshot."""
    return json.loads((SRC / "etags.json").read_text())


def item_files():
    """{(planet collection, item id): set of Planet file hrefs} from work/source."""
    out = {}
    for d in sorted(p for p in SRC.iterdir() if p.is_dir()):
        for f in d.glob("*.json"):
            if f.name != "collection.json":
                doc = json.loads(f.read_text())
                out[(d.name, doc["id"])] = {a["href"] for a in doc.get("assets", {}).values()}
    return out


def published_records():
    """The bucket's Zarr manifest and checksum rows (empty before the first publish)."""
    out = []
    for name in ("zarr_manifest.jsonl", "upstream_checksums.jsonl"):
        try:
            out.append(read_jsonl(http_get(f"{PUB}/data/{name}").decode()))
        except urllib.error.HTTPError as e:
            if e.code != 404:
                raise
            out.append([])
    return out


def local_records():
    return [read_jsonl((WORK / n).read_text()) if (WORK / n).exists() else []
            for n in ("zarr_manifest.jsonl", "upstream_checksums.jsonl")]


def stale_files(heads, records):
    """Files whose records are not of the version Planet serves now (tools/upstream.py)."""
    return out_of_date(heads, *records, asset_hrefs(hdf5_only=True))


def recorded_since(records, files, since):
    """{(collection, item)} whose files have a conversion, checksum or revision of one made
    after `since`: in a manual rebuild, the items whose files were redone or whose store
    metadata (sizes) changed."""
    # Current rows only: a revision of a store an href no longer uses changes nothing.
    newer = {h for rows in records for h, r in latest(rows, "href").items() if max(stamp(r)) > since}
    return {k for k, hrefs in files.items() if hrefs & newer}


def touched_items(state, hashes, replaced, files):
    """{planet collection: item ids added, edited, or with a replaced file}."""
    out = {}
    rep = set(replaced)
    for pid, new in hashes.items():
        old = state["collections"].get(pid, {}).get("items", {})
        ids = {i for i, h in new.items() if old.get(i) != h}
        ids |= {i for i in new if files.get((pid, i), set()) & rep}
        if ids:
            out[pid] = ids
    return out


def item_updated(old_rec, hashes, touched, stamp, default):
    """Each item's last-change time: now for a touched item, else what was recorded, else
    the collection's previous `synced` (or default)."""
    old = old_rec.get("item_updated", {}) if old_rec else {}
    base = old_rec.get("synced", default) if old_rec else default
    return {i: stamp if i in touched else old.get(i, base) for i in sorted(hashes)}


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


def restyled():
    """The collections with a published image under older render settings, or with none
    published at all, from data/visuals.jsonl: a settings change merged by hand makes a run
    proceed even when Planet changed nothing."""
    import scene_visuals
    try:
        rows = scene_visuals.parse_table(http_get(f"{PUB}/data/visuals.jsonl").decode()).values()
    except urllib.error.HTTPError as exc:
        if exc.code not in (403, 404):
            raise
        rows = []
    table = {r["key"]: r for r in rows}
    out = []
    # Only the scenes the tracked collections list: a removed scene's row stays in the table.
    for pid, cc in CFG["collections"].items():
        cid = cc.get("id", pid)
        path = ROOT / "catalog" / cid / "collection.json"
        if not path.exists():
            continue  # a theme added to the config and not built yet: nothing published to restyle
        col = json.loads(path.read_text())
        ids = [link["href"].split("/")[1] for link in col["links"] if link["rel"] == "item"]
        version = scene_visuals.visual_version(cid)
        if any(table.get(scene_visuals.row_key(cid, i), {}).get("version") != version for i in ids):
            out.append(cid)
    return out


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
    styled = restyled()
    for c in styled:
        print(f"images under older render settings: {c}")
    output(changed="true" if moved or styled else "false")
    return 0


def item_lags(src_item, published, man, sums, updated=None):
    """Whether a published item does not link what the records make current: the latest
    Zarr store of each of its HDF5 files, and the latest checksum of each Planet file; or,
    with `updated`, whether its updated time is not the one the sync state gives it."""
    if published is None:
        return True
    if updated is not None and published.get("properties", {}).get("updated") != updated:
        return True
    pub = {a["href"]: a for a in published.get("assets", {}).values()}
    for a in src_item.get("assets", {}).values():
        h = a["href"]
        if a.get("type") == "application/x-hdf5" and h in man:
            z = pub.get(f"{PUB}/{man[h]['rel']}")
            if z is None or z.get("file:size") != man[h]["bytes"]:
                return True
        if h in sums and (pub.get(h, {}).get("file:checksum"), pub.get(h, {}).get("file:size")) != \
                (sums[h]["checksum"], sums[h]["size"]):
            return True
    return False


def catalog_lag(records, state):
    """{planet collection: item ids} whose published item JSON lags the records or the sync
    state, and the collections whose published collection.json has another `updated` than
    the state (with an empty set). This finds what any interrupted run, scheduled or manual,
    published part of but never finished."""
    import concurrent.futures as cf
    man, sums = (latest(rows, "href") for rows in records)
    jobs = []
    for pid, cc in CFG["collections"].items():
        for f in sorted((SRC / pid).glob("*.json")) if (SRC / pid).exists() else []:
            if f.name != "collection.json":
                jobs.append((pid, cc.get("id", pid), json.loads(f.read_text())))

    def expected(pid, iid):
        rec = state["collections"].get(pid, {})
        return rec.get("item_updated", {}).get(iid, rec.get("synced", CFG["synced"]))

    def collection_lags(pid):
        cid = CFG["collections"][pid].get("id", pid)
        try:
            col = json.loads(http_get(f"{PUB}/{cid}/collection.json"))
        except urllib.error.HTTPError as e:
            if e.code not in (403, 404):
                raise
            return True
        return col.get("updated") != state["collections"].get(pid, {}).get("synced", CFG["synced"])

    def one(job):
        pid, cid, it = job
        try:
            pub = json.loads(http_get(f"{PUB}/{cid}/{it['id']}/{it['id']}.json"))
        except urllib.error.HTTPError as e:
            if e.code not in (403, 404):
                raise
            pub = None
        return pid, it["id"], item_lags(it, pub, man, sums, expected(pid, it["id"]))
    out = {}
    with cf.ThreadPoolExecutor(16) as ex:
        for pid, iid, lags in ex.map(one, jobs):
            if lags:
                out.setdefault(pid, set()).add(iid)
        for pid, lags in zip(CFG["collections"], ex.map(collection_lags, CFG["collections"])):
            if lags:
                out.setdefault(pid, set())
    return out


def carry_over(state, due, touched, hashes):
    """Add the collections and items an unfinished earlier run started on (pending_due)."""
    for pid, ids in (state.get("pending_due") or {}).items():
        if pid in CFG["collections"]:
            due.setdefault(pid, "unfinished in an earlier run")
            touched.setdefault(pid, set()).update(i for i in ids if i in hashes.get(pid, {}))


def diff(state, hashes, replaced=(), files=None):
    """Collections whose items changed or whose files Planet replaced, as {planet id: reason},
    and Planet collections we do not list."""
    due = {}
    rep = set(replaced)
    files = files or {}
    for pid in CFG["collections"]:
        old = state["collections"].get(pid, {}).get("items", {})
        new = hashes.get(pid, {})
        added = sorted(set(new) - set(old))
        removed = sorted(set(old) - set(new))
        edited = sorted(i for i in set(old) & set(new) if old[i] != new[i])
        swapped = sorted(i for i in new if files.get((pid, i), set()) & rep)
        if added or removed or edited or swapped:
            due[pid] = f"{len(added)} added, {len(removed)} removed, {len(edited)} edited, " \
                       f"{len(swapped)} with replaced files ({', '.join((added + removed + edited + swapped)[:5])})"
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
    fetch_visuals_table()


def fetch_visuals_table():
    """Start work/visuals.jsonl from the bucket's data/visuals.jsonl, so only scenes without a
    current published image are rendered. A local row stays where it is newer and its image is
    here at its size (rendered on this machine, not yet published)."""
    import scene_visuals
    try:
        remote = scene_visuals.parse_table(http_get(f"{PUB}/data/visuals.jsonl").decode())
    except urllib.error.HTTPError as exc:
        if exc.code not in (403, 404):
            raise
        remote = {}
    for k, r in scene_visuals.read_table().items():
        img = scene_visuals.image_path(r["collection"], r["id"])
        if (k not in remote or r["rendered"] > remote[k]["rendered"]) and img.exists() \
                and img.stat().st_size == r["size"]:
            remote[k] = r
    scene_visuals.write_table(remote)


def unconverted():
    """HDF5 files with no store converted from their current version (tools/convert_all.py)."""
    import csv
    return stale_hrefs({r["href"] for r in csv.DictReader((WORK / "hdf5_sizes.csv").open())})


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
    unlisted = sorted(set(hashes) - set(CFG["collections"]))
    for pid in unlisted:
        print(f"NOTICE: Planet lists a collection this catalog does not: {pid}. Review it and add it to "
              "tools/catalog_config.yaml by hand. It is left out of this run.")
        shutil.rmtree(SRC / pid)  # nothing downstream may measure, convert or checksum it
        hashes.pop(pid)
    # One sweep is the snapshot of the whole run: conversion, hashing and the final check
    # all compare against it, and a file that changes during the run fails it.
    heads = sweep(asset_hrefs())
    write_heads(heads)
    records = published_records()
    replaced = stale_files(heads, records)
    for h in replaced:
        print(f"no record of the current version: {h}")
    files = item_files()
    due, _ = diff(state, hashes, replaced, files)
    touched = touched_items(state, hashes, replaced, files)
    carry_over(state, due, touched, hashes)
    for pid, ids in catalog_lag(records, state).items():
        due.setdefault(pid, f"its published collection or {len(ids)} items lag the records or state "
                            f"({', '.join(sorted(ids)[:5])})")
        touched.setdefault(pid, set()).update(ids)
    for pid, why in due.items():
        print(f"due: {pid}: {why}")
    if a.force:
        due = {pid: "forced" for pid in CFG["collections"]}
    probe = crawl_probe()
    output(due=",".join(CFG["collections"][p].get("id", p) for p in due) or "none")
    styled = restyled()
    for c in styled:
        print(f"restyle: {c}: images under older render settings")
    if not a.confirm:
        print("dry run: nothing converted or published")
        return 0
    if not due and not styled:
        state.update(probe=probe, last_check=now(), pending=False)
        put_state(state)
        print("nothing changed")
        return 0

    fetch_work_files()
    # Recorded before anything is converted or published: if this run stops after publishing
    # a record, the next one still rebuilds these collections and items.
    state.update(pending=True, pending_due={pid: sorted(touched.get(pid, set())) for pid in due})
    put_state(state)
    run([PY, "tools/measure_hdf5.py", "--use-heads"])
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

    run([PY, "tools/checksum_upstream.py", "--workers", "8", "--use-heads"])  # new and replaced COGs and masks
    left = stale_files(heads, local_records())
    if left:
        raise SystemExit(f"{len(left)} files still have no record of their current version, e.g. {left[0]}")
    run([PY, "tools/upload_zarr.py", "--confirm", "--manifests"])
    stamp = now()
    for pid in due:
        old = state["collections"].get(pid)
        state["collections"][pid] = {
            "synced": stamp, "items": hashes.get(pid, {}),
            "item_updated": item_updated(old, hashes.get(pid, {}), touched.get(pid, set()), stamp, CFG["synced"])}
    # A restyled collection publishes new images and overview: it gets a new `updated` too, so
    # git_behind sees a run that published it and did not commit. Its items keep their times.
    for pid, cc in CFG["collections"].items():
        if cc.get("id", pid) in styled and pid not in due and pid in state["collections"]:
            state["collections"][pid]["synced"] = stamp
    state.update(probe=probe, last_check=stamp, pending=False)
    state.pop("pending_due", None)
    STATE.write_text(json.dumps(state, indent=1, sort_keys=True) + "\n")
    cids = [CFG["collections"][p].get("id", p) for p in due]
    run([PY, "tools/build_catalog.py"])
    # The due collections, and any other whose images were rendered under older settings: a
    # settings change merged by hand re-renders on the next run, so no item loses its image.
    stale = subprocess.run([PY, "tools/scene_visuals.py", "--stale"], check=True, capture_output=True, cwd=ROOT,
                           text=True).stdout.split()
    # The restyled collections (by the published table) as well as the locally stale ones: an
    # image rendered here and not yet published is current locally, but its collection's
    # overview and thumbnail still need this run.
    rebuild = list(dict.fromkeys([*cids, *styled, *stale]))
    if not rebuild:
        # An empty --only would mean every collection.
        raise SystemExit("nothing to rebuild: no collection is due and no image is stale")
    only = [x for c in rebuild for x in ("--only", c)]
    # New and replaced scenes' map images (the others are reused from the published table),
    # then the overviews built from them.
    run([PY, "tools/scene_visuals.py", *only])
    run([PY, "tools/build_visuals.py", *only], env={**os.environ, "REBUILD_OVERVIEW": "1"})
    sheets = [c for c in rebuild if c in CFG["visuals"]["contact_sheets"]]
    maps = [c for c in rebuild if c not in sheets]
    if sheets:
        run([PY, "tools/contact_sheet.py", *sheets])
    if maps and os.environ.get("SKILL"):
        run(["bash", "tools/thumbnails.sh", *maps])
    elif maps:
        print("SKILL is unset: keeping the previous footprint-map thumbnails", flush=True)
    run([PY, "tools/build_visuals.py", "--file-meta-only", *only])
    run([PY, "tools/build_docs.py"])
    run([PY, "tests/run_all.py"], env={**os.environ, "CI_LIGHT": "1"})
    run([PY, "tools/publish.py", "--confirm"])
    # Only now, with the images published, may the table list them.
    run([PY, "tools/scene_visuals.py", "--publish-table"])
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
    probe = crawl_probe()
    heads = sweep(asset_hrefs())
    write_heads(heads)
    # The bucket's records, not this checkout's: a store converted here but never uploaded
    # must not pass.
    records = published_records()
    # build_catalog.py reads this checkout's records: they must choose what the bucket's do.
    for name, mine, theirs, fields in (("Zarr manifest", local_records()[0], records[0],
                                        ("rel", "source_etag", "objects", "bytes", "levels")),
                                       ("checksums", local_records()[1], records[1], ("checksum", "etag", "size"))):
        a_, b_ = latest(mine, "href"), latest(theirs, "href")
        diff_ = sorted(h for h in set(a_) | set(b_)
                       if h not in a_ or h not in b_ or any(a_[h].get(f) != b_[h].get(f) for f in fields))
        if diff_:
            raise SystemExit(f"the local {name} differs from the bucket's for {len(diff_)} files, e.g. "
                             f"{diff_[0]}: upload what is new (upload_zarr.py --confirm --manifests), then "
                             "run tools/sync.py fetch")
    left = stale_files(heads, records)
    if left:
        raise SystemExit(f"{len(left)} files have no published conversion or checksum of the version Planet "
                         f"serves now, e.g. {left[0]}: run tools/measure_hdf5.py, convert_all.py, "
                         "checksum_upstream.py and upload_zarr.py --confirm --manifests first")
    remote = remote_state() or {}
    old = remote.get("collections", {})
    stamp_now = now()
    files = item_files()
    touched = touched_items({"collections": old}, hashes, [], files)
    for pid, rec in old.items():
        for p, iid in recorded_since(records, {k: v for k, v in files.items() if k[0] == pid}, rec.get("synced", "")):
            touched.setdefault(p, set()).add(iid)

    def changed(pid):
        return pid in touched or set(old.get(pid, {}).get("items", {})) != set(hashes.get(pid, {}))

    # A collection whose published images are of older render settings is restyled by this
    # rebuild, as by a scheduled run: it gets a new time too, its items keep theirs.
    styled = set(restyled())

    def synced(pid):
        # Keep a collection's time while its items, files and images are as last synced.
        rec = old.get(pid)
        if rec is None:
            return CFG["synced"]
        return stamp_now if changed(pid) or CFG["collections"][pid].get("id", pid) in styled else rec["synced"]

    state = {"probe": probe, "last_check": stamp_now, "pending": False,
             "collections": {pid: {"synced": synced(pid), "items": hashes.get(pid, {}),
                                   "item_updated": item_updated(old.get(pid), hashes.get(pid, {}),
                                                                touched.get(pid, set()) if pid in old else set(),
                                                                stamp_now, CFG["synced"])}
                             for pid in CFG["collections"]}}
    STATE.write_text(json.dumps(state, indent=1, sort_keys=True) + "\n")
    print(f"wrote {STATE.relative_to(ROOT)}: {sum(map(len, hashes.values()))} items. Build and publish, "
          "then run `tools/sync.py init --confirm` to publish this baseline.")
    return 0


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("probe")
    sub.add_parser("fetch", help="copy the bucket's Zarr manifest and checksums into work/ (before a manual rebuild)")
    r = sub.add_parser("run")
    r.add_argument("--confirm", action="store_true")
    r.add_argument("--force", action="store_true", help="rebuild the collections even if no item changed")
    r.add_argument("--max-convert", type=int, default=12, help="HDF5 files to convert in one run")
    i = sub.add_parser("init")
    i.add_argument("--confirm", action="store_true")
    a = ap.parse_args()
    return {"probe": cmd_probe, "run": cmd_run, "init": cmd_init,
            "fetch": lambda _a: fetch_work_files() or 0}[a.cmd](a)


if __name__ == "__main__":
    sys.exit(main())
