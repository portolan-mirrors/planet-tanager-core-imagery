"""Crawl Planet's Tanager Core Imagery STAC into work/source/.

Writes work/source/catalog.json, work/source/<planet collection>/collection.json and one
<item>.json per item. Each item gets a `_source_href` key with the URL it was read from, which
tools/build_catalog.py uses for the canonical and via links.

Usage: crawl_source.py
"""
import concurrent.futures as cf
import json
import pathlib
import sys
import urllib.request
from urllib.parse import urljoin

ROOT_URL = "https://www.planet.com/data/stac/tanager-core-imagery/catalog.json"
OUT = pathlib.Path(__file__).resolve().parent.parent / "work" / "source"


def get(url):
    with urllib.request.urlopen(url, timeout=60) as r:
        return json.load(r)


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    cat = get(ROOT_URL)
    (OUT / "catalog.json").write_text(json.dumps(cat, indent=1))
    items = []
    for link in cat["links"]:
        if link["rel"] != "child":
            continue
        curl = urljoin(ROOT_URL, link["href"])
        col = get(curl)
        d = OUT / col["id"]
        d.mkdir(exist_ok=True)
        (d / "collection.json").write_text(json.dumps(col, indent=1))
        items += [(col["id"], urljoin(curl, il["href"])) for il in col["links"] if il["rel"] == "item"]

    def fetch(job):
        cid, url = job
        it = get(url)
        it["_source_href"] = url
        (OUT / cid / f"{it['id']}.json").write_text(json.dumps(it, indent=1))

    with cf.ThreadPoolExecutor(16) as ex:
        list(ex.map(fetch, items))
    print(len(items), "items")
    return 0


if __name__ == "__main__":
    sys.exit(main())
