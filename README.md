# Planet Tanager Core Imagery: Portolan mirror

[Open in data browser](https://browser.portolan-sdi.org/#/external/data.source.coop/portolan-mirrors/planet-tanager-core-imagery/catalog.json) · [Source repository](https://github.com/portolan-mirrors/planet-tanager-core-imagery) · [Report a problem](https://github.com/portolan-mirrors/planet-tanager-core-imagery/issues) · [Hosting repository](https://source.coop/portolan-mirrors/planet-tanager-core-imagery)

This repository builds a [Portolan](https://www.portolan-sdi.org/) catalog of Planet's open [Tanager Core Imagery](https://www.planet.com/data/stac/tanager-core-imagery/catalog.json): hyperspectral scenes from the Tanager-1 imaging spectrometer, in Planet's nine theme collections. It converts each scene's radiance and surface reflectance HDF5 cubes to Zarr v3 and links Planet's COGs in place.

- Published catalog: <https://data.source.coop/portolan-mirrors/planet-tanager-core-imagery/catalog.json>
- Hosting page: <https://source.coop/portolan-mirrors/planet-tanager-core-imagery>
- What the data is, and how to read it: [catalog/README.md](catalog/README.md) and [catalog/AGENTS.md](catalog/AGENTS.md)
- How this repository works, what git tracks, how to rebuild and publish: [AGENTS.md](AGENTS.md)

The data is © Planet Labs PBC under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Attribute it as "Tanager STAC Data, available at www.planet.com/data/stac © [YEAR] Planet Labs PBC. All Rights Reserved", with [YEAR] the year of capture, and preface that with "Adapted from" for the Zarr stores. The code in this repository is under the [LICENSE](LICENSE) file.

Contact: nissim@radiant.earth.
