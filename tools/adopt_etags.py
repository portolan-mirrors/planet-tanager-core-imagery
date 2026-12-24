"""One-off migration: record the upstream ETag on the manifest and checksum rows written
before rows carried one.

A row gets the ETag Planet serves now only when the file cannot have changed since the row
was made: its Last-Modified is before CUTOFF (when this mirror first read the files) and its
size equals the recorded one. Any other row is left alone, so tools/convert_all.py and
tools/checksum_upstream.py redo it. Adopted rows get a `revised` time, so the merge in
tools/upload_zarr.py prefers them to the bucket's older copies.

Usage: adopt_etags.py [--confirm]   then: upload_zarr.py --confirm --manifests
"""
import argparse
import concurrent.futures as cf
import email.utils
import json
import pathlib
import sys
import urllib.request

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from upstream import WORK, latest, now, read_jsonl, retry  # noqa: E402

CUTOFF = "2026-12-23T00:00:00Z"  # the first crawl and conversion started after this
MANIFEST = WORK / "zarr_manifest.jsonl"
CHECKSUMS = WORK / "upstream_checksums.jsonl"


def head(href):
    def once():
        with urllib.request.urlopen(urllib.request.Request(href, method="HEAD"), timeout=60) as r:
            mod = email.utils.parsedate_to_datetime(r.headers["Last-Modified"])
            if not r.headers.get("ETag"):
                raise ValueError(f"{href}: the response has no ETag")
            return {"etag": r.headers.get("ETag"), "size": int(r.headers["Content-Length"]),
                    "modified": mod.strftime("%Y-%m-%dT%H:%M:%SZ")}
    return retry(once)


def adopt(rows, key, size_field, etag_field, heads, stamp):
    """Rows with the ETag filled where it is safe; the number adopted and refused."""
    cur = latest(rows, key)
    ok = refused = 0
    for r in cur.values():
        if r.get(etag_field):
            continue
        h = heads.get(r["href"])
        if h and h["modified"] < CUTOFF and h["size"] == r[size_field]:
            r[etag_field] = h["etag"]
            r["revised"] = stamp
            ok += 1
        else:
            refused += 1
    return ok, refused


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--confirm", action="store_true")
    a = p.parse_args()
    man, sums = read_jsonl(MANIFEST.read_text()), read_jsonl(CHECKSUMS.read_text())
    hrefs = sorted({r["href"] for r in man} | {r["href"] for r in sums})
    with cf.ThreadPoolExecutor(16) as ex:
        heads = dict(zip(hrefs, ex.map(head, hrefs)))
    print(f"{len(heads)} files; newest Last-Modified {max(h['modified'] for h in heads.values())}")
    stamp = now()
    for name, rows, key, size, field, path in (("manifest", man, "rel", "source_bytes", "source_etag", MANIFEST),
                                               ("checksums", sums, "href", "size", "etag", CHECKSUMS)):
        ok, refused = adopt(rows, key, size, field, heads, stamp)
        print(f"{name}: {ok} rows adopted, {refused} left to redo")
        if a.confirm:
            path.write_text("".join(json.dumps(r) + "\n" for r in rows))
    return 0


if __name__ == "__main__":
    sys.exit(main())
