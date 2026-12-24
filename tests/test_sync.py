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
    check(upstream.stamp({"revised": "z", "converted": "a"}) == "z", "stamp: revised comes first")
    bucket = [{"rel": "s", "bytes": 1, "converted": "2026-01-02T00:00:00Z"}]
    stale_local = [{"rel": "s", "bytes": 9, "converted": "2026-01-01T00:00:00Z"}]
    newer_local = [{"rel": "s", "bytes": 7, "converted": "2026-01-02T00:00:00Z", "revised": "2026-01-03T00:00:00Z"}]
    tie_local = [{"rel": "s", "bytes": 8, "converted": "2026-01-02T00:00:00Z"}]
    check(upload_zarr.merged(stale_local, bucket, "rel")[0]["bytes"] == 1, "merge: a stale checkout loses")
    check(upload_zarr.merged(newer_local, bucket, "rel")[0]["bytes"] == 7, "merge: a newer revision wins")
    check(upload_zarr.merged(tie_local, bucket, "rel")[0]["bytes"] == 1, "merge: the bucket wins a tie")
    both = upload_zarr.merged([{"rel": "x"}], [{"rel": "y"}], "rel")
    check({r["rel"] for r in both} == {"x", "y"}, "merge: rows of either side are kept")


def test_versioned_rel_and_staleness():
    item, key = "20250101_000000_00_4001", "ortho_sr_hdf5"
    base = f"data/{item}/{item}_ortho_sr.zarr"
    check(convert_all.zarr_rel(item, key) == base, "rel: a first conversion has the plain name")
    check(convert_all.zarr_rel(item, key, {base}) == base.replace(".zarr", ".r2.zarr"), "rel: a replacement gets .r2")
    check(convert_all.zarr_rel(item, key, {base, base.replace(".zarr", ".r2.zarr")}).endswith(".r3.zarr"),
          "rel: and then .r3")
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


def test_state_transitions():
    pid = next(iter(sync.CFG["collections"]))
    state = {"assets": {"h1": "e1", "h2": "e2"},
             "collections": {pid: {"synced": "T0", "items": {"i1": "x", "i2": "y"},
                                   "item_updated": {"i1": "T-1", "i2": "T0"}}}}
    heads = {"h1": {"etag": "e1"}, "h2": {"etag": "E2"}, "h3": {"etag": "e3"}}
    replaced = sync.replaced_files(state, heads)
    check(replaced == ["h2"], f"replaced: only a known file with a new ETag counts, got {replaced}")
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


def main():
    for t in (test_retry, test_crawl_get, test_latest_and_merge, test_versioned_rel_and_staleness,
              test_state_transitions, test_upload_verify):
        t()
    for m in FAILS:
        print("FAIL", m)
    if FAILS:
        return 1
    print("OK: sync bookkeeping (retries, row choice and merge, replacements, state, upload check)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
