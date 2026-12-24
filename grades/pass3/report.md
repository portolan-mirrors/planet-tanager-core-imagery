# Grade: B (pass 3, local catalog)

**B.** Every claim I checked holds and every example runs. Four areas stay at B because of minor defects: four rashid PTL-CAT-001 warnings, locator-map thumbnails, missing theme narrative in 7 of 9 collection READMEs, and boilerplate repeated across collections. Maintenance rose to A because all 276 items now have `updated`. That makes 4 of the other 7 areas A, and the overall grade needs 5 to rise.

Facts: [facts.json](facts.json). Python reruns with the full dependency set: [python_rerun.json](python_rerun.json). Findings with evidence: [report.json](report.json).

| Area | Grade | Main reason |
|---|---|---|
| Machine contract | B | rashid 0 errors and 4 PTL-CAT-001 warnings (F1); the imaging-mode codes are now defined |
| Honesty and drift | A | About 105 claims checked, all supported; counts are generated and CI checks the stated outputs weekly |
| Documentation | B | Complete at every level, but 7 of 9 collection READMEs lack theme narrative (F3); one grammar slip (F5); glint use not cited (F6) |
| Access | A | All 43 blocks pass against published URLs; cross-collection join, overview groups, reprojection, swath lookup |
| Visuals | B | Good styles, distinct palettes, valid legends; 8 of 9 thumbnails fail "data is the subject" (F2) |
| Organization | A | Mirrors Planet's nine themes at one level, with clean IDs |
| Maintenance | A | Catalog, collections and all 276 items have `updated`; provenance links, contact, navigation links, generated docs |
| Concision | B | Three README sections are boilerplate across all 9 collections; AGENTS similarity up to 0.89 (F4) |

## A and A+ requirements not met

The grade is B, so the A requirements do not change it. Their status:
- git, ci, logo: met.
- registry: not met. The catalog is not yet in `portolan-sdi/portolan-registry`, and submission PR #460 is open. A registry-submission review would waive this requirement.

A+ requirements not met:
- rashid-clean: 4 warnings.
- candid: there is no section on inappropriate uses, no positional accuracy figure (Planet's `ground_control` is not explained), and no bias mitigations.
- narrative: see F3.
- experience: see F2.

## Findings

All findings are minor. There are no invented claims.

- **F1 (machine contract):** rashid raises PTL-CAT-001 on agriculture (44 items), coastal-water-bodies (43), natural-lands (72) and urban (58). Fix: group those items into subcatalogs, or get the rule relaxed for item lists and record the decision.
- **F2 (visuals):** "The thumbnail is a locator map of the scene footprints, not imagery." Seven thumbnails are world maps with one dot per scene. In the fire thumbnail the footprints are small clusters in an empty frame. Only the rocx2025 thumbnail passes. Fix: render each card from `overview.tif` or from a scene's `ortho_visual` COG.
- **F3 (documentation):** "core imagery data products from Tanager-1 for Fire applications". Seven READMEs open with Planet's generic sentence, and their paragraph ends with an empty slot. They never say what the scenes show. Fix: add a sourced theme paragraph for each in `tools/catalog_config.yaml`.
- **F4 (concision):** The sections "Assets of each scene", "License and attribution" and "Provenance" repeat in all 9 READMEs. Fix: replace them with a one-line link to the root README.
- **F5 (documentation):** "1 of the 44 scenes have" (agriculture README, line 92). Fix: make the verb agree with the count in `tools/build_docs.py`.
- **F6 (documentation):** "methane studies use it offshore" (root AGENTS.md, line 150) has no citation. The catalog's two "Brazil Offshore" glint scenes in ghg-plumes support the statement. Fix: cite those scenes, or a published study.

## What I could not check

- **Python blocks in the collector:** all 32 failed with `ImportError` because the collector installed `xarray` without `zarr`. That is an environment failure, not a catalog defect. I reran all 32 with xarray, zarr>=3.1, dask, fsspec, aiohttp, requests, pyproj, numpy and duckdb. All exit 0 and print the stated results ([python_rerun.json](python_rerun.json)).
- **Registry:** the collector skips the registry lookup for a local tree. I checked the registry repository by hand.
- **Unverified:** the number of bytes transferred by a pixel read ("a few megabytes"). The 1.9 GB store size is confirmed from `file:size`.
- **Data checks:** not run (`--no-data`), as instructed. The only reads were a few small ones: three `zarr.json` documents and two range requests to check the CORS claim.
