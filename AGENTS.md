# AGENTS.md: planet-tanager-core-imagery

The git-backed Portolan mirror of Planet's open [Tanager Core Imagery](https://www.planet.com/data/stac/tanager-core-imagery/catalog.json). It publishes to `s3://portolan-mirrors/planet-tanager-core-imagery` through the Source Cooperative proxy, and readers use `https://data.source.coop/portolan-mirrors/planet-tanager-core-imagery/catalog.json`.

Read `catalog/README.md` and `catalog/AGENTS.md` first. They are the published documentation, and they describe the data and the Zarr stores.

## The publish boundary

`catalog/` is the published catalog. Everything in it is published, and nothing outside it ever is. `tools/publish.py` syncs it 1:1 and never deletes. The Zarr stores are not in `catalog/`. `tools/upload_zarr.py` uploads them to `data/` in the same product.

## What git tracks and what it does not

| Tracked | Generated, ignored by git, published |
|---|---|
| `catalog/catalog.json`, `catalog/*/collection.json`, every `README.md` and `AGENTS.md`, `catalog/*/styles/`, thumbnails, the icon | item JSON `catalog/<collection>/<scene>/<scene>.json`, the scene map images `<scene>_visual.tif` beside it, `items.parquet`, `footprints.parquet`, `footprints.pmtiles`, `overview.tif` |

Item JSON is generated from Planet's STAC and the Zarr manifest, so it never enters git. CI rebuilds it before the gates run (`.github/workflows/ci.yml`). Never commit a Zarr, GeoParquet, PMTiles or COG file.

## Generated files: edit the generator

Never hand-edit a generated file. Change the generator and rebuild.

| File | Generator |
|---|---|
| items and `collection.json` | `tools/build_catalog.py`, with prose in `tools/catalog_config.yaml` |
| `<scene>_visual.tif`, the item asset `visual`, `work/visuals.jsonl` (published as `data/visuals.jsonl`) | `tools/scene_visuals.py`, with the bands and stretches in `tools/catalog_config.yaml` (`visuals`) |
| `items.parquet`, `footprints.parquet`, `footprints.pmtiles`, `styles/`, `overview.tif` | `tools/build_visuals.py` |
| `thumbnail.png` | `tools/contact_sheet.py` for the collections in `visuals.contact_sheets`; `tools/thumbnails.sh` (portolan-thumbnails skill scripts and chiitiler) for the others (`snow-ice`, `fire`, `rocx2025`) |
| root `catalog.json`, every `README.md`, collection `AGENTS.md` | `tools/build_docs.py` |
| `catalog/_assets/icon.png` | `tools/make_icon.py` |

`catalog/AGENTS.md` at the root is hand-written. Every claim in it is quoted from Planet or measured from the published files, and every code block in it runs in `tests/test_queries.py`.

## Rebuild

Needs, besides `requirements.txt`: GDAL (`gdalwarp`, `gdal_translate`), tippecanoe, `gpio` (`pip install geoparquet-io`), `rashid>=0.5.2,<0.6.0`, Node 24.12 or newer with `stac-node-validator@2.0.0`, and for thumbnails the portolan-thumbnails skill and chiitiler.

```bash
set -euo pipefail  # each step needs the previous one; a failed gate must stop the publish
uv venv .venv
uv pip install --python .venv/bin/python -r requirements.txt
.venv/bin/python tools/crawl_source.py         # Planet's STAC into work/source/
.venv/bin/python tools/sync.py fetch           # the bucket's manifest and checksums, so only missing stores are converted
.venv/bin/python tools/measure_hdf5.py         # HDF5 sizes into work/hdf5_sizes.csv
.venv/bin/python tools/convert_all.py          # HDF5 to Zarr in $TANAGER_SCRATCH, about 2.5 h
.venv/bin/python tools/checksum_upstream.py    # size and sha256 of every Planet asset
.venv/bin/python tools/upload_zarr.py --confirm --manifests
.venv/bin/python tools/sync.py init            # baseline for the scheduled sync; sets each collection's `updated`
.venv/bin/python tools/build_catalog.py
.venv/bin/python tools/scene_visuals.py        # each scene's map image; only new, replaced or restyled ones
.venv/bin/python tools/build_visuals.py        # REBUILD_OVERVIEW=1 to redo the overview mosaics, minutes each
.venv/bin/python tools/contact_sheet.py
SKILL=<portolan-thumbnails skill dir> PORT=<chiitiler port> tools/thumbnails.sh   # the collections not in visuals.contact_sheets
.venv/bin/python tools/build_visuals.py --file-meta-only
.venv/bin/python tools/make_icon.py
.venv/bin/python tools/build_docs.py
.venv/bin/python tests/run_all.py
.venv/bin/python tools/publish.py --confirm
.venv/bin/python tools/scene_visuals.py --publish-table  # only after the images are published
.venv/bin/python tools/sync.py init --confirm  # publish the baseline only now, after the catalog
```

Four one-off migrations brought the stores and records made before the tools did these things up to date, all on 2026-12-24, and were then removed so a stale checkout cannot run them again. They are in git history: `tools/patch_store_attrs.py` (two metadata attributes), `tools/add_pyramids.py` (the overview pyramids, in place), `tools/fix_fill_values.py` (each array's Zarr `fill_value` set to its CF `_FillValue`) and `tools/adopt_etags.py` (upstream ETags on the existing manifest and checksum rows). A fresh conversion needs none of them: `tools/convert_zarr.py` sets both fill values and calls `tools/pyramid.py`, and `tools/convert_all.py` and `tools/checksum_upstream.py` record the ETags.

Planet can replace a file behind the same URL. `tools/sync.py` notices from its ETag, and `tools/convert_all.py` converts the new version into a new store. Every conversion since 2026-12-25 has its own path, `<scene>_<product>.<id>.zarr` with the first 12 hex digits of its conversion id, so a published store is never overwritten and two runs never share a store. Manifest and checksum rows carry a time stamp, and the current row of a store or file is the latest (`tools/upstream.py`).

Run the conversion under a memory limit: one surface reflectance file needs about 7 GB.

## Sync

`.github/workflows/sync.yml` runs `tools/sync.py` daily: it probes Planet's ETags, converts new HDF5 files on the runner, rebuilds only the due collections, publishes, and commits the tracked metadata to `main` as `chore(sync): ...`. Its state is `data/sync_state.json` in the bucket. In a manual full rebuild, run `tools/sync.py init` before `tools/build_catalog.py` and `tools/sync.py init --confirm` after publishing, as above, so the next scheduled run starts from the rebuilt catalog. README.md, "How this mirror stays current", describes every step. Sync commits are made by the workflow; review them with `roborev review <sha>` like any other commit.

## Publishing

Changes merged by hand are published by hand. The maintainer (nissim@radiant.earth) runs, after each merge to `main`:

```bash
.venv/bin/python tools/publish.py            # dry run
.venv/bin/python tools/publish.py --confirm  # upload; needs Source Cooperative credentials
```

Locally, `catalog.publish.yaml` names the AWS profile `source-coop-proxy`, which has `credential_process = source-coop creds` and `endpoint_url = https://data.source.coop`. Use boto3 from the project `.venv`, not the system boto3. In CI, the sync job assumes the org OIDC role and overrides the target with `PUBLISH_WRITE_PREFIX`, `PUBLISH_ENDPOINT_URL` and `PUBLISH_PROFILE`. This repository uses `tools/publish.py` and never `portolan push`.

## Checks

- `tests/run_all.py`: links, the publish boundary, STAC schemas (stac-node-validator) and Portolan conformance (rashid 0.5.2, `--no-data`). CI runs it on every pull request.
- `tests/test_queries.py`: runs every documented code block against the published data. `.github/workflows/docs-check.yml` runs it on pull requests that change docs and every Monday, and keeps one issue open while it fails.

## Upstream

Planet's STAC is the source of truth for scenes, footprints and properties. Report data problems to Planet.
