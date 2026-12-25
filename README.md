# Planet Tanager Core Imagery: Portolan mirror

[Open in data browser](https://browser.portolan-sdi.org/#/external/data.source.coop/portolan-mirrors/planet-tanager-core-imagery/catalog.json) · [Source repository](https://github.com/portolan-mirrors/planet-tanager-core-imagery) · [Report a problem](https://github.com/portolan-mirrors/planet-tanager-core-imagery/issues) · [Hosting repository](https://source.coop/portolan-mirrors/planet-tanager-core-imagery)

This repository builds a [Portolan](https://www.portolan-sdi.org/) catalog of Planet's open [Tanager Core Imagery](https://www.planet.com/data/stac/tanager-core-imagery/catalog.json): hyperspectral scenes from the Tanager-1 imaging spectrometer, in Planet's nine theme collections. It converts each scene's radiance and surface reflectance HDF5 cubes to Zarr v3 and links Planet's COGs in place.

- Published catalog: <https://data.source.coop/portolan-mirrors/planet-tanager-core-imagery/catalog.json>
- Hosting page: <https://source.coop/portolan-mirrors/planet-tanager-core-imagery>
- What the data is, and how to read it: [catalog/README.md](catalog/README.md) and [catalog/AGENTS.md](catalog/AGENTS.md)
- How this repository works, what git tracks, how to rebuild and publish: [AGENTS.md](AGENTS.md)

## How this mirror stays current

Planet adds Tanager scenes as it tasks the satellite, so [`.github/workflows/sync.yml`](.github/workflows/sync.yml) runs [`tools/sync.py`](tools/sync.py) every day at 07:23 UTC, with no person or agent involved:

1. **Probe.** Ten HEAD requests read the ETag of Planet's `catalog.json` and of each theme's `collection.json`, and compare them with the state file in the bucket, `data/sync_state.json`. The probe also reads `data/visuals.jsonl`, and a theme with a scene whose map image is missing or was rendered under older settings (a settings change merged by hand) is restyled: rebuilt like a due theme, without converting anything. When nothing moved and nothing needs restyling, the run ends. On Mondays the run skips the probe, re-hashes every item JSON and checks every file, because an edited item or a replaced file need not change a collection's ETag.
2. **Diff.** The job crawls Planet's STAC and compares a sha256 of every item JSON with the state file. It also sends a HEAD request for each of the about 1,400 files the items link, and compares each ETag with the one recorded when the mirror converted or hashed that file (`source_etag` in `data/zarr_manifest.jsonl`, `etag` in `data/upstream_checksums.jsonl`). A theme is due when Planet added, removed or edited one of its items, or replaced one of their files behind the same URL, or when an earlier run started on it and stopped. A theme Planet adds that this catalog does not list is reported in the log and never added: a new theme needs a review first.
3. **Convert.** Each new or replaced HDF5 file is downloaded, converted to Zarr with its overview pyramid (`tools/pyramid.py`), uploaded and deleted, one at a time, on the GitHub runner. One file needs about 4 GB of disk (the HDF5 file and its store with the pyramid) and up to 7 GB of memory, which fits a public-repository runner. A run converts at most 12 files and records the rest as pending; the next run continues. The catalog changes only once every new file has its store. A replaced file gets a new store next to the old one (`<scene>_<product>.<id>.zarr`, named after its conversion), so the published store never changes while readers use it, and the item moves to the new store when the catalog is rebuilt.
4. **Rebuild and publish.** The job records the size and sha256 of the new and replaced upstream assets, rebuilds the items and collections, renders the true-colour map image (`visual`) of each new or replaced scene of the due themes, and of every scene whose image predates a change to the render settings (`tools/scene_visuals.py`; the other scenes keep theirs, listed in `data/visuals.jsonl`, and those themes are rebuilt too), rebuilds `items.parquet`, `footprints.parquet`, `footprints.pmtiles`, `overview.tif` (a mosaic of the map images) and the thumbnail of each due theme (a contact sheet of six scenes, or for `snow-ice`, `fire` and `rocx2025` a footprint map; a map that fails the blank probe keeps the previous one), regenerates the READMEs, runs the gates, publishes, and then publishes `data/visuals.jsonl`. Only the due and restyled themes get a new `updated` time, and only their new, edited or replaced items get a new item `updated` time. A second job commits the tracked metadata to `main`, and a failed scheduled run opens or updates one issue.

The job signs in with the portolan-mirrors organisation's OIDC role, so the repository stores no credentials. Run it by hand from the Actions tab, with a force flag, or as a dry run that prints what is due and why. Locally: `python tools/sync.py run` (dry run) and `python tools/sync.py run --confirm`.

Removed scenes leave the catalog when Planet removes them, but their Zarr stores stay in the bucket.

## License

The data is © Planet Labs PBC under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Attribute it as "Tanager STAC Data, available at www.planet.com/data/stac © [YEAR] Planet Labs PBC. All Rights Reserved", with [YEAR] the year of capture, and preface that with "Adapted from" for the Zarr stores. The code in this repository is under the [LICENSE](LICENSE) file.

Contact: nissim@radiant.earth.
