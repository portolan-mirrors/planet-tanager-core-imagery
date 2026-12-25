"""Shared helpers for Planet's upstream files and the records this mirror keeps of them.

Planet can replace a file behind an unchanged href. The mirror notices by its ETag:
  * work/upstream_heads.json  {href: {"etag", "size"}} from HEAD requests (`sweep`), written by
                              tools/sync.py and tools/measure_hdf5.py
  * each Zarr manifest row    `source_etag` of the HDF5 it was converted from, and `converted`
  * each checksum row         `etag` of the file it hashed, and `checked`
A record whose ETag differs from the current one is stale and is redone.

Several rows can describe one href or one store over time. `latest()` picks the current one
by `stamp()`: first the version time (`converted` for a store, `checked` for a checksum), so a
later conversion of a replaced file always wins; then the revision time (`revised`, set when
a tool corrects a row's metadata), which orders rows of one version. Rows from before the
stamps existed count as oldest.
"""
import concurrent.futures as cf
import datetime as dt
import http.client
import json
import pathlib
import time
import urllib.error
import urllib.request

ROOT = pathlib.Path(__file__).resolve().parent.parent
WORK = ROOT / "work"
HEADS = WORK / "upstream_heads.json"
PLANET_HOST = "https://storage.googleapis.com/"
TRANSIENT = (http.client.IncompleteRead, urllib.error.URLError, TimeoutError, ConnectionError)


def now():
    return dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def retry(fn, tries=5, wait=1.0):
    """Call fn(), retrying transient network errors and HTTP 5xx with exponential backoff."""
    for n in range(tries):
        try:
            return fn()
        except urllib.error.HTTPError as e:
            if e.code < 500 or n == tries - 1:
                raise
        except TRANSIENT:
            if n == tries - 1:
                raise
        time.sleep(wait * 2 ** n)


def head(href):
    """{"etag", "size"} of one upstream file."""
    def once():
        req = urllib.request.Request(href, method="HEAD")
        with urllib.request.urlopen(req, timeout=60) as r:
            etag = r.headers.get("ETag")
            if not etag:  # without one, a replaced file could never be told apart
                raise ValueError(f"{href}: the response has no ETag")
            return {"etag": etag, "size": int(r.headers["Content-Length"])}
    return retry(once)


def sweep(hrefs, workers=16):
    """HEAD every href; raises if any fails, so a missing answer never reads as unchanged."""
    hrefs = sorted(set(hrefs))
    with cf.ThreadPoolExecutor(workers) as ex:
        return dict(zip(hrefs, ex.map(head, hrefs)))


def asset_hrefs(src=WORK / "source", hdf5_only=False):
    """Every Planet-hosted asset href of the crawled items."""
    out = set()
    for f in pathlib.Path(src).glob("*/*.json"):
        if f.name == "collection.json":
            continue
        for a in json.loads(f.read_text()).get("assets", {}).values():
            if a["href"].startswith(PLANET_HOST) and (not hdf5_only or a.get("type") == "application/x-hdf5"):
                out.add(a["href"])
    return out


def load_heads():
    return json.loads(HEADS.read_text()) if HEADS.exists() else {}


def write_heads(heads):
    WORK.mkdir(exist_ok=True)
    HEADS.write_text(json.dumps(heads, indent=1, sort_keys=True) + "\n")


def stamp(row):
    """Sort key of a row: (version time, revision time)."""
    return (row.get("converted") or row.get("checked") or row.get("rendered") or "", row.get("revised") or "")


def version_key(row):
    """Key of a checksum row: one per version (href and ETag) of a file. The checksums keep
    every version, as the stores do, so each store always has the checksum of its source."""
    return f"{row['href']} {row.get('etag')}"


def latest(rows, key):
    """{key: the current row}, key a field name or a function of the row. Of rows with the
    same key, the latest stamp wins; between equal stamps, the later row in the input."""
    out = {}
    get = key if callable(key) else (lambda r: r[key])
    for r in rows:
        k = get(r)
        if k not in out or stamp(r) >= stamp(out[k]):
            out[k] = r
    return out


def read_jsonl(text):
    return [json.loads(line) for line in text.splitlines() if line.strip()]


def out_of_date(heads, manifest_rows, checksum_rows, hdf5):
    """The hrefs whose records are not of the version Planet serves now. Every file needs a
    checksum of that version; an HDF5 file (in `hdf5`) also needs a Zarr conversion of it.
    A file with no record at all is out of date too. Each needs converting or hashing."""
    man = latest(manifest_rows, "href")
    # The latest checksum, not any: a file changed A -> B -> A has a checksum of A, but the
    # published records describe B until A is hashed again.
    sums = latest(checksum_rows, "href")
    out = []
    for href, h in sorted(heads.items()):
        ok = href in sums and sums[href].get("etag") == h["etag"]
        if href in hdf5:
            ok = ok and href in man and man[href].get("source_etag") == h["etag"]
        if not ok:
            out.append(href)
    return out
