"""Crawl Planet's Tanager Core Imagery STAC into work/source/.

Builds a fresh snapshot in work/source.new/ and swaps it in only when every fetch succeeded, so
a scene Planet removed leaves no stale file behind and a failed crawl keeps the last snapshot.
Writes work/source/catalog.json, work/source/<planet collection>/collection.json and one
<item>.json per item. Each item gets a `_source_href` key with the URL it was read from, which
tools/build_catalog.py uses for the canonical and via links.

Usage: crawl_source.py
"""
import concurrent.futures as cf
import http.client
import json
import pathlib
import re
import shutil
import sys
import time
import urllib.error
import urllib.request
from urllib.parse import urljoin

SCENE_ID = re.compile(r"[0-9]{8}_[0-9]{6}_[0-9]{2}_[0-9a-f]{4}", re.ASCII)
ROOT_URL = "https://www.planet.com/data/stac/tanager-core-imagery/catalog.json"
DEST = pathlib.Path(__file__).resolve().parent.parent / "work" / "source"
OUT = DEST.with_name("source.new")
_CFG = DEST.parent.parent / "tools" / "catalog_config.yaml"
try:
    import yaml
    LISTED = set(yaml.safe_load(_CFG.read_text())["collections"])
except ImportError:  # without PyYAML, crawl every theme
    LISTED = None


def get(url, tries=5):
    """Fetch JSON, retrying the truncated or failed reads Planet's bucket sometimes serves."""
    for n in range(tries):
        try:
            with urllib.request.urlopen(url, timeout=60) as r:
                return json.load(r)
        except urllib.error.HTTPError as e:
            if e.code < 500 or n == tries - 1:
                raise
        except (http.client.IncompleteRead, urllib.error.URLError, TimeoutError, ConnectionError):
            if n == tries - 1:
                raise
        time.sleep(2 ** n)


def main():
    shutil.rmtree(OUT, ignore_errors=True)
    OUT.mkdir(parents=True)
    cat = get(ROOT_URL)
    (OUT / "catalog.json").write_text(json.dumps(cat, indent=1))
    items = []
    for link in cat["links"]:
        if link["rel"] != "child":
            continue
        curl = urljoin(ROOT_URL, link["href"])
        col = get(curl)
        if not isinstance(col.get("id"), str) or not re.fullmatch(r"[A-Za-z0-9_-]+", col["id"], re.ASCII):
            raise SystemExit(f"unexpected collection id {col.get('id')!r} at {curl}")
        d = OUT / col["id"]
        d.mkdir(exist_ok=True)
        (d / "collection.json").write_text(json.dumps(col, indent=1))
        # Items only for the themes this catalog lists: an unreviewed theme is reported by
        # tools/sync.py from its collection.json alone and never blocks the crawl.
        if LISTED is None or col["id"] in LISTED:
            items += [(col["id"], urljoin(curl, il["href"])) for il in col["links"] if il["rel"] == "item"]

    def fetch(job):
        cid, url = job
        it = get(url)
        # The id becomes a file name: accept only Planet's scene id pattern.
        if not isinstance(it.get("id"), str) or not SCENE_ID.fullmatch(it["id"]):
            raise SystemExit(f"unexpected item id {it.get('id')!r} at {url}")
        it["_source_href"] = url
        (OUT / cid / f"{it['id']}.json").write_text(json.dumps(it, indent=1))

    with cf.ThreadPoolExecutor(16) as ex:
        list(ex.map(fetch, items))
    old = DEST.with_name("source.old")
    shutil.rmtree(old, ignore_errors=True)
    if DEST.exists():
        DEST.rename(old)
    OUT.rename(DEST)
    shutil.rmtree(old, ignore_errors=True)
    print(len(items), "items")
    return 0


if __name__ == "__main__":
    sys.exit(main())
