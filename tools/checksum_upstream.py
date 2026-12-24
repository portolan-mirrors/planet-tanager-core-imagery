"""Stream every unique upstream asset of Planet's STAC and record its size and sha2-256.

Appends to work/upstream_checksums.jsonl: {"href", "size", "checksum", "etag", "checked"} per
line, where checksum is the multihash hex (1220 + sha256) that file:checksum uses. An href is
hashed again only when its latest row's ETag differs from the one Planet serves now (a file
replaced behind the same href), so a rerun is cheap: one HEAD per file. A read shorter than
the file's Content-Length is retried, never recorded. Nothing is kept on disk.

Usage: checksum_upstream.py [--workers 12]
"""
import argparse
import concurrent.futures as cf
import hashlib
import json
import pathlib
import sys
import threading
import urllib.request

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from upstream import WORK, asset_hrefs, latest, load_heads, now, read_jsonl, retry, sweep, write_heads  # noqa: E402

OUT = WORK / "upstream_checksums.jsonl"
LOCK = threading.Lock()


def one(href, etag):
    def once():
        h, n = hashlib.sha256(), 0
        with urllib.request.urlopen(href, timeout=120) as r:
            want = int(r.headers["Content-Length"])
            got = r.headers.get("ETag")
            if not got:
                raise ValueError(f"{href}: the response has no ETag")
            if got != etag:
                raise RuntimeError(f"{href}: Planet serves ETag {got}, not {etag} of the sweep: rerun later")
            while chunk := r.read(8 << 20):
                h.update(chunk)
                n += len(chunk)
        if n != want:
            raise ConnectionError(f"{href}: read {n} of {want} bytes")
        return {"href": href, "size": n, "checksum": "1220" + h.hexdigest(), "etag": etag, "checked": now()}
    rec = retry(once, tries=4)  # a short read is retried; a changed file is not
    with LOCK, OUT.open("a") as fh:
        fh.write(json.dumps(rec) + "\n")
    return rec


def stale(rows, heads):
    """The hrefs with no checksum, or whose latest checksum is of an older version of the file."""
    cur = latest(rows, "href")
    return sorted(h for h, v in heads.items() if h not in cur or cur[h].get("etag") != v["etag"])


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--workers", type=int, default=12)
    p.add_argument("--use-heads", action="store_true",
                   help="take the ETags from work/upstream_heads.json (tools/sync.py's sweep) instead of a new sweep")
    a = p.parse_args()
    rows = read_jsonl(OUT.read_text()) if OUT.exists() else []
    hrefs = asset_hrefs()
    if a.use_heads:
        saved = load_heads()
        missing = sorted(hrefs - set(saved))
        if missing:
            raise SystemExit(f"{len(missing)} files are not in work/upstream_heads.json, e.g. {missing[0]}")
        heads = {h: saved[h] for h in hrefs}
    else:
        heads = sweep(hrefs)
        write_heads({**load_heads(), **heads})
    todo = stale(rows, heads)
    print(f"{len(heads)} files, {len(todo)} to hash", flush=True)
    fails = 0
    with cf.ThreadPoolExecutor(a.workers) as ex:
        futs = [ex.submit(one, h, heads[h]["etag"]) for h in todo]
        for i, f in enumerate(cf.as_completed(futs), 1):
            try:
                f.result()
            except Exception as e:  # noqa: BLE001
                fails += 1
                print("FAIL", e, flush=True)
            if i % 100 == 0:
                print(i, flush=True)
    print(f"finished, {fails} failures", flush=True)
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
