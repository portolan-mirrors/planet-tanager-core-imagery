#!/usr/bin/env python3
"""Unit tests of the sync bookkeeping, with no network and no credentials.

Covers the retry of Planet reads (tools/upstream.py, tools/crawl_source.py), the choice of
the current manifest and checksum rows and their merge with the bucket's, the ETag test that
finds a file Planet replaced behind the same href, versioned store paths for a replacement,
the sync state transitions (due collections, touched items, item `updated` times), and the
uploader's bucket check.

Run: python3 tests/test_sync.py
"""
import http.client
import json
import io
import pathlib
import sys
import tempfile
import urllib.error

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import checksum_upstream  # noqa: E402
import convert_all  # noqa: E402
import crawl_source  # noqa: E402
import sync  # noqa: E402
import publish  # noqa: E402
import upload_zarr  # noqa: E402
import upstream  # noqa: E402

FAILS = []


def check(cond, msg):
    if not cond:
        FAILS.append(msg)


def raises(exc, fn):
    try:
        fn()
    except exc:
        return True
    return False


def test_retry():
    calls = []

    def flaky():
        calls.append(1)
        if len(calls) < 3:
            raise http.client.IncompleteRead(b"x", 10)
        return "ok"
    check(upstream.retry(flaky, wait=0) == "ok" and len(calls) == 3, "retry: transient errors are retried")

    calls.clear()

    def missing():
        calls.append(1)
        raise urllib.error.HTTPError("u", 404, "nf", {}, None)
    check(raises(urllib.error.HTTPError, lambda: upstream.retry(missing, wait=0)) and len(calls) == 1,
          "retry: a 404 is not retried")

    calls.clear()

    def down():
        calls.append(1)
        raise urllib.error.HTTPError("u", 503, "busy", {}, None)
    check(raises(urllib.error.HTTPError, lambda: upstream.retry(down, tries=3, wait=0)) and len(calls) == 3,
          "retry: a lasting 5xx is raised after the last try")

    def always_short():
        raise http.client.IncompleteRead(b"", 5)
    check(raises(http.client.IncompleteRead, lambda: upstream.retry(always_short, tries=2, wait=0)),
          "retry: exhausted retries raise the error")


class FakeResponse(io.BytesIO):
    def __init__(self, body, etag):
        super().__init__(body)
        self.headers = {"ETag": etag}

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def test_crawl_get():
    calls = []

    def urlopen(url, timeout):
        calls.append(url)
        if len(calls) == 1:
            raise http.client.IncompleteRead(b"{", 100)
        return FakeResponse(b'{"id": "x"}', '"e1"')
    real, real_retry = crawl_source.urllib.request.urlopen, crawl_source.retry
    crawl_source.urllib.request.urlopen = urlopen
    crawl_source.retry = lambda fn: upstream.retry(fn, wait=0)
    try:
        doc = crawl_source.get("https://example.org/c.json", record=True)
    finally:
        crawl_source.urllib.request.urlopen, crawl_source.retry = real, real_retry
    check(doc == {"id": "x"} and len(calls) == 2, "crawl: a truncated read is retried")
    check(crawl_source.ETAGS.get("https://example.org/c.json") == '"e1"', "crawl: the saved response's ETag is kept")


def test_latest_and_merge():
    rows = [{"k": "a", "v": 1}, {"k": "a", "v": 2, "converted": "2026-01-02T00:00:00Z"},
            {"k": "a", "v": 3, "converted": "2026-01-01T00:00:00Z"}, {"k": "b", "v": 4}, {"k": "b", "v": 5}]
    cur = upstream.latest(rows, "k")
    check(cur["a"]["v"] == 2, "latest: the newest stamp wins")
    check(cur["b"]["v"] == 5, "latest: on equal stamps the later row wins")
    cur = upstream.latest([{"k": "a", "converted": "T1"}, {"k": "a", "converted": "T0", "revised": "T9"}], "k")
    check(cur["a"]["converted"] == "T1", "latest: a later conversion beats a later revision of an older one")
    cur = upstream.latest([{"k": "a", "v": 1}, {"k": "a", "v": 2, "revised": "T9"}, {"k": "a", "v": 3}], "k")
    check(cur["a"]["v"] == 2, "latest: within one version, the latest revision wins")
    bucket = [{"rel": "s", "bytes": 1, "converted": "2026-01-02T00:00:00Z"}]
    stale_local = [{"rel": "s", "bytes": 9, "converted": "2026-01-01T00:00:00Z"}]
    newer_local = [{"rel": "s", "bytes": 7, "converted": "2026-01-02T00:00:00Z", "revised": "2026-01-03T00:00:00Z"}]
    tie_local = [{"rel": "s", "bytes": 8, "converted": "2026-01-02T00:00:00Z"}]
    check(upload_zarr.merged(stale_local, bucket, "rel")[0]["bytes"] == 1, "merge: a stale checkout loses")
    check(upload_zarr.merged(newer_local, bucket, "rel")[0]["bytes"] == 1, "merge: a local revision never replaces a published row")
    newer_version = [{"rel": "s", "bytes": 5, "converted": "2026-01-03T00:00:00Z"}]
    check(upload_zarr.merged(newer_version, bucket, "rel")[0]["bytes"] == 5, "merge: a newer version wins")
    check(upload_zarr.merged(tie_local, bucket, "rel")[0]["bytes"] == 1, "merge: the bucket wins a tie")
    both = upload_zarr.merged([{"rel": "x"}], [{"rel": "y"}], "rel")
    check({r["rel"] for r in both} == {"x", "y"}, "merge: rows of either side are kept")


def test_versioned_rel_and_staleness():
    item, key = "20250101_000000_00_4001", "ortho_sr_hdf5"
    base = f"data/{item}/{item}_ortho_sr.zarr"
    free = lambda rel: False  # noqa: E731
    cid = "0123456789abcdef"
    mine = base.replace(".zarr", ".0123456789ab.zarr")
    check(convert_all.zarr_rel(item, key, cid, taken=free) == mine, "rel: a new store is named after its conversion id")
    check(convert_all.zarr_rel(item, key, "fedcba9876543210", {mine}, free) != mine, "rel: two conversions, two paths")
    check(raises(RuntimeError, lambda: convert_all.zarr_rel(item, key, cid, {mine}, free)),
          "rel: a path in the manifest is refused")
    check(raises(RuntimeError, lambda: convert_all.zarr_rel(item, key, cid, set(), lambda rel: rel == mine)),
          "rel: a path already in the bucket is refused, even if this checkout does not know it")
    with tempfile.TemporaryDirectory() as tmp:
        real = convert_all.UPLOADED
        convert_all.UPLOADED = pathlib.Path(tmp) / "uploaded.txt"
        convert_all.UPLOADED.write_text("data/a.zarr\ndata/b.zarr\n")
        try:
            rows = [{"href": "A", "rel": "data/a.zarr", "source_etag": "1"},
                    {"href": "B", "rel": "data/b.zarr", "source_etag": "1"},
                    {"href": "B", "rel": "data/b.r2.zarr", "source_etag": "2", "converted": "2026-01-01T00:00:00Z"}]
            heads = {"A": {"etag": "1"}, "B": {"etag": "1"}, "C": {"etag": "1"}}
            got = convert_all.stale_hrefs(["A", "B", "C", "D"], rows, heads)
        finally:
            convert_all.UPLOADED = real
    # B's latest row (r2, never uploaded) is not finished; C was never converted; D has no
    # HEAD answer but also no row; A is current.
    check(got == ["B", "C", "D"], f"stale: wrong hrefs {got}")
    with tempfile.TemporaryDirectory() as tmp:
        real = convert_all.UPLOADED
        convert_all.UPLOADED = pathlib.Path(tmp) / "uploaded.txt"
        convert_all.UPLOADED.write_text("data/a.zarr\n")
        try:
            got = convert_all.stale_hrefs(["A"], [{"href": "A", "rel": "data/a.zarr", "source_etag": "1"}],
                                          {"A": {"etag": "2"}})
        finally:
            convert_all.UPLOADED = real
    check(got == ["A"], "stale: a file replaced behind the same href is converted again")
    sums = [{"href": "A", "etag": "1"}, {"href": "B", "etag": "1"}]
    check(checksum_upstream.stale(sums, {"A": {"etag": "1"}, "B": {"etag": "2"}, "C": {"etag": "1"}}) == ["B", "C"],
          "checksums: new and replaced files are hashed")


class FakeBody(io.BytesIO):
    def __init__(self, body, headers):
        super().__init__(body)
        self.headers = headers

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def test_checksum_reads():
    def serve(responses):
        calls = []

        def urlopen(url, timeout):
            calls.append(url)
            return responses[min(len(calls), len(responses)) - 1]()
        return urlopen, calls
    real_open, real_out, real_retry = checksum_upstream.urllib.request.urlopen, checksum_upstream.OUT, checksum_upstream.retry
    with tempfile.TemporaryDirectory() as tmp:
        checksum_upstream.OUT = pathlib.Path(tmp) / "sums.jsonl"
        checksum_upstream.retry = lambda fn, tries: upstream.retry(fn, tries=tries, wait=0)
        try:
            short = lambda: FakeBody(b"abc", {"Content-Length": "5", "ETag": '"e"'})  # noqa: E731
            full = lambda: FakeBody(b"abcde", {"Content-Length": "5", "ETag": '"e"'})  # noqa: E731
            checksum_upstream.urllib.request.urlopen, calls = serve([short, full])
            rec = checksum_upstream.one("https://x/f", '"e"')
            check(len(calls) == 2 and rec["size"] == 5, "checksum: a short read is retried, not recorded")
            checksum_upstream.urllib.request.urlopen, calls = serve([short])
            check(raises(ConnectionError, lambda: checksum_upstream.one("https://x/g", '"e"')),
                  "checksum: a read that stays short fails")
            other = lambda: FakeBody(b"abcde", {"Content-Length": "5", "ETag": '"new"'})  # noqa: E731
            checksum_upstream.urllib.request.urlopen, calls = serve([other])
            check(raises(RuntimeError, lambda: checksum_upstream.one("https://x/h", '"e"')) and len(calls) == 1,
                  "checksum: a file changed since the sweep fails at once")
            noetag = lambda: FakeBody(b"abcde", {"Content-Length": "5"})  # noqa: E731
            checksum_upstream.urllib.request.urlopen, calls = serve([noetag])
            check(raises(ValueError, lambda: checksum_upstream.one("https://x/i", '"e"')),
                  "checksum: a response without an ETag fails")
            rows = upstream.read_jsonl(checksum_upstream.OUT.read_text())
            check([r["href"] for r in rows] == ["https://x/f"], "checksum: only the complete read is recorded")
        finally:
            checksum_upstream.urllib.request.urlopen = real_open
            checksum_upstream.OUT, checksum_upstream.retry = real_out, real_retry


def test_state_transitions():
    pid = next(iter(sync.CFG["collections"]))
    state = {"collections": {pid: {"synced": "T0", "items": {"i1": "x", "i2": "y"},
                                   "item_updated": {"i1": "T-1", "i2": "T0"}}}}
    # h1 a COG, h2 an HDF5 Planet replaced (new ETag), h4 an HDF5 hashed but never converted,
    # h3 a new file with no record.
    heads = {"h1": {"etag": "e1"}, "h2": {"etag": "E2"}, "h3": {"etag": "e3"}, "h4": {"etag": "e4"}}
    man = [{"href": "h2", "rel": "r", "source_etag": "e2"}]
    sums = [{"href": "h1", "etag": "e1"}, {"href": "h2", "etag": "e2"}, {"href": "h4", "etag": "e4"}]
    replaced = upstream.out_of_date(heads, man, sums, {"h2", "h4"})
    check(replaced == ["h2", "h3", "h4"], f"out_of_date: replaced, unrecorded and unconverted files, got {replaced}")
    man2 = man + [{"href": "h2", "rel": "r2", "source_etag": "E2", "converted": "T1"},
                  {"href": "h4", "rel": "r4", "source_etag": "e4", "converted": "T1"}]
    sums2 = sums + [{"href": "h2", "etag": "E2", "checked": "T1"}, {"href": "h3", "etag": "e3", "checked": "T1"}]
    check(upstream.out_of_date(heads, man2, sums2, {"h2", "h4"}) == [], "out_of_date: all redone, nothing left")
    old_revised = man2 + [{"href": "h2", "rel": "r", "source_etag": "e2", "revised": "T9"}]
    check(upstream.out_of_date(heads, old_revised, sums2, {"h2", "h4"}) == [],
          "out_of_date: a later revision of the old store does not make it current again")
    since = sync.recorded_since([man2, sums2], {(pid, "i1"): {"h1"}, (pid, "i2"): {"h2"}}, "T0")
    check(since == {(pid, "i2")}, f"recorded_since: items with files redone after the sync, got {since}")
    replaced = ["h2"]
    files = {(pid, "i1"): {"h1"}, (pid, "i2"): {"h2"}}
    hashes = {pid: {"i1": "x", "i2": "y"}}
    due, _ = sync.diff(state, hashes, replaced, files)
    check(pid in due and "1 with replaced files" in due[pid], "diff: a replaced file makes its collection due")
    due, _ = sync.diff(state, hashes, [], files)
    check(pid not in due, "diff: nothing changed, nothing due")
    hashes2 = {pid: {"i1": "x2", "i2": "y", "i3": "z"}}
    due, _ = sync.diff(state, hashes2, [], files)
    check(pid in due and "1 added" in due[pid] and "1 edited" in due[pid], "diff: added and edited items")
    touched = sync.touched_items(state, hashes2, replaced, files)
    check(touched.get(pid) == {"i1", "i2", "i3"}, f"touched: edited, replaced and added items, got {touched}")
    upd = sync.item_updated(state["collections"][pid], hashes2[pid], {"i1"}, "T1", "T00")
    check(upd == {"i1": "T1", "i2": "T0", "i3": "T0"}, f"item_updated: touched now, others kept, got {upd}")
    src = {"assets": {"h": {"href": "H", "type": "application/x-hdf5"}, "v": {"href": "V", "type": "image/tiff"}}}
    man = {"H": {"rel": "data/s/new.zarr", "bytes": 7}}
    sums = {"H": {"checksum": "c1", "size": 1}, "V": {"checksum": "c2", "size": 2}}
    good = {"assets": {"z": {"href": f"{sync.PUB}/data/s/new.zarr", "file:size": 7},
                       "h": {"href": "H", "file:checksum": "c1", "file:size": 1},
                       "v": {"href": "V", "file:checksum": "c2", "file:size": 2}}}
    check(not sync.item_lags(src, good, man, sums), "item_lags: an item linking the current records is current")
    old = json.loads(json.dumps(good))
    old["assets"]["z"]["href"] = f"{sync.PUB}/data/s/old.zarr"
    check(sync.item_lags(src, old, man, sums), "item_lags: an item linking an older store lags")
    old = json.loads(json.dumps(good))
    old["assets"]["v"]["file:checksum"] = "c0"
    check(sync.item_lags(src, old, man, sums), "item_lags: an item with an older checksum lags")
    check(sync.item_lags(src, None, man, sums), "item_lags: an unpublished item lags")
    dated = json.loads(json.dumps(good))
    dated["properties"] = {"updated": "T1"}
    check(not sync.item_lags(src, dated, man, sums, "T1"), "item_lags: the expected updated time is current")
    check(sync.item_lags(src, dated, man, sums, "T2"), "item_lags: another updated time lags")
    old = json.loads(json.dumps(good))
    old["assets"]["z"]["file:size"] = 6
    check(sync.item_lags(src, old, man, sums), "item_lags: an item with an older store size lags")
    due, touched = {}, {}
    sync.carry_over({"pending_due": {pid: ["i1", "gone"], "not-listed": ["x"]}}, due, touched, hashes)
    check(pid in due and touched.get(pid) == {"i1"} and "not-listed" not in due,
          "carry_over: an unfinished run's collections and surviving items are taken up again")
    upd = sync.item_updated(None, {"a": "1"}, set(), "T1", "T00")
    check(upd == {"a": "T00"}, "item_updated: a collection with no record starts at the default")


def test_upload_verify():
    class Pages:
        def __init__(self, objs):
            self.objs = objs

        def paginate(self, **kw):
            return [{"Contents": self.objs}]

    class Client:
        def __init__(self, objs):
            self.objs = objs

        def get_paginator(self, name):
            return Pages(self.objs)
    row = {"objects": 2, "bytes": 30}
    check(upload_zarr.verify(Client([{"Size": 10}, {"Size": 20}]), "b", "k", row) == (2, 30),
          "verify: a complete store passes")
    check(raises(RuntimeError, lambda: upload_zarr.verify(Client([{"Size": 10}]), "b", "k", row)),
          "verify: a missing object fails")
    check(raises(RuntimeError, lambda: upload_zarr.verify(Client([{"Size": 10}, {"Size": 21}]), "b", "k", row)),
          "verify: a wrong size fails")


def test_restored_version():
    heads = {"c.tif": {"etag": "A"}}
    sums = [{"href": "c.tif", "etag": "A", "checked": "T1"}, {"href": "c.tif", "etag": "B", "checked": "T2"}]
    check(upstream.out_of_date(heads, [], sums, set()) == ["c.tif"],
          "out of date: a file restored to an older version is hashed again")


def test_conditional_manifest_write():
    class Conflict(Exception):
        response = {"Error": {"Code": "PreconditionFailed"}}

    class Client:
        def __init__(self):
            self.body, self.etag, self.puts = b'{"rel": "a"}\n', '"1"', 0

        def get_object(self, Bucket, Key):
            return {"Body": io.BytesIO(self.body), "ETag": self.etag}

        def put_object(self, Bucket, Key, Body, ContentType, **cond):
            self.puts += 1
            if self.puts == 1:  # someone else published in between
                self.body, self.etag = b'{"rel": "a"}\n{"rel": "b"}\n', '"2"'
                raise Conflict()
            if cond.get("IfMatch") != self.etag:
                raise Conflict()
            self.body = Body
    c = Client()
    rows = upload_zarr.put_merged(c, "bkt", "k", [{"rel": "c"}], "rel")
    check({r["rel"] for r in rows} == {"a", "b", "c"} and c.puts == 2,
          "manifest write: a concurrent publish is merged in, not overwritten")


def test_publish_waves():
    w = publish.publish_wave
    check([w("p/fire/items.parquet"), w("p/fire/styles/month.json"), w("p/fire/thumbnail.png")] == [0, 0, 0],
          "waves: data files first")
    check(w("p/fire/20250101_000000_00_4001/20250101_000000_00_4001.json") == 1, "waves: items second")
    check([w("p/fire/collection.json"), w("p/fire/README.md")] == [2, 2], "waves: the documents that link them")
    check(w("p/catalog.json") == 3, "waves: the root catalog last")


def main():
    for t in (test_retry, test_crawl_get, test_checksum_reads, test_latest_and_merge, test_versioned_rel_and_staleness,
              test_state_transitions, test_upload_verify, test_publish_waves,
              test_conditional_manifest_write, test_restored_version):
        t()
    for m in FAILS:
        print("FAIL", m)
    if FAILS:
        return 1
    print("OK: sync bookkeeping (retries, row choice and merge, replacements, state, upload check)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
