"""Stream every unique upstream asset of Planet's STAC once and record its size and sha2-256.

Writes work/upstream_checksums.jsonl: {"href", "size", "checksum"} per line, where checksum is
the multihash hex (1220 + sha256) that file:checksum uses. Resumable: hrefs already in the
file are skipped. Nothing is kept on disk.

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

ROOT = pathlib.Path(__file__).resolve().parent.parent
SRC = ROOT / "work" / "source"
OUT = ROOT / "work" / "upstream_checksums.jsonl"
LOCK = threading.Lock()


def hrefs():
    out = set()
    for f in SRC.glob("*/*.json"):
        doc = json.loads(f.read_text())
        for a in doc.get("assets", {}).values():
            if a["href"].startswith("https://storage.googleapis.com/"):
                out.add(a["href"])
    return sorted(out)


def one(href):
    h = hashlib.sha256()
    n = 0
    for attempt in range(4):
        try:
            h, n = hashlib.sha256(), 0
            with urllib.request.urlopen(href, timeout=120) as r:
                while chunk := r.read(8 << 20):
                    h.update(chunk)
                    n += len(chunk)
            break
        except Exception:  # noqa: BLE001 - retry, then fail loudly
            if attempt == 3:
                raise
    rec = {"href": href, "size": n, "checksum": "1220" + h.hexdigest()}
    with LOCK, OUT.open("a") as fh:
        fh.write(json.dumps(rec) + "\n")
    return rec


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--workers", type=int, default=12)
    a = p.parse_args()
    done = set()
    if OUT.exists():
        done = {json.loads(line)["href"] for line in OUT.read_text().splitlines()}
    todo = [h for h in hrefs() if h not in done]
    print(f"{len(done)} done, {len(todo)} to do", flush=True)
    fails = 0
    with cf.ThreadPoolExecutor(a.workers) as ex:
        for i, f in enumerate(cf.as_completed([ex.submit(one, h) for h in todo]), 1):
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
