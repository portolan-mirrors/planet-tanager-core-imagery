#!/usr/bin/env python3
"""Run every documented query in catalog/**/*.md against the published data.

Each ```python block runs in a fresh interpreter and each ```sql block runs in DuckDB with
httpfs. A block fails when it errors, or when a SQL block returns no rows. Every block states its
result in the prose right after it, and the test checks it: "prints `X`" means the output
contains X, and "returns `N` rows" means a SQL block returns exactly N rows. A block with no
stated result fails. Put `<!-- query: skip -->` on the line before a fence to exempt a fragment.

Needs network access and: xarray, zarr, dask, fsspec, aiohttp, pyproj, numpy, duckdb.

Run: python3 tests/test_queries.py [file.md ...]
"""
import pathlib
import re
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
# The prose after a block is a lookahead, so it never swallows the next block.
BLOCK = re.compile(r"(<!-- query: skip -->\n)?```(python|sql)\n(.*?)```(?=(.{0,400}))", re.S)
PRINTS = re.compile(r"prints `([^`]+)`")
ROWS = re.compile(r"returns `([0-9]+)` rows?")


def run_python(code):
    return subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, timeout=600)


def run_sql(code):
    import duckdb
    con = duckdb.connect()
    con.execute("INSTALL httpfs; LOAD httpfs;")
    rows = con.execute(code).fetchall()
    return rows


def main(argv):
    files = [pathlib.Path(a).resolve() for a in argv] or sorted((ROOT / "catalog").rglob("*.md"))
    failures, ran = [], 0
    for f in files:
        text = f.read_text()
        for skip, lang, code, after in BLOCK.findall(text):
            after = after.split("```")[0]  # the prose up to the next block only
            if skip:
                continue
            ran += 1
            where = f"{f.relative_to(ROOT)}: {lang} block starting {code.strip().splitlines()[0][:60]!r}"
            expect = PRINTS.search(after)
            nrows = ROWS.search(after) if lang == "sql" else None
            if not expect and not nrows:
                failures.append(f"{where}: states no result (\"prints `...`\" or \"returns `N` rows\")")
                continue
            try:
                if lang == "python":
                    r = run_python(code)
                    if r.returncode:
                        failures.append(f"{where}: exit {r.returncode}\n{r.stderr[-800:]}")
                        continue
                    out = r.stdout
                else:
                    rows = run_sql(code)
                    if not rows:
                        failures.append(f"{where}: no rows")
                        continue
                    if nrows and len(rows) != int(nrows.group(1)):
                        failures.append(f"{where}: expected {nrows.group(1)} rows, got {len(rows)}")
                        continue
                    out = repr(rows)
                if expect and expect.group(1) not in out:
                    failures.append(f"{where}: expected output {expect.group(1)!r}, got {out[-300:]!r}")
                    continue
                print(f"ok    {where}")
            except Exception as e:  # noqa: BLE001 - any failure fails the block
                failures.append(f"{where}: {e}")
    for msg in failures:
        print(f"FAIL  {msg}")
    print(f"{ran} blocks, {len(failures)} failures")
    return 1 if failures or not ran else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
