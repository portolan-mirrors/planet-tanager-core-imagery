# Grade: B (pass 2, pre-publish, local catalog)

**B.** Every claim I checked holds and every example runs. Five areas sit at B because of minor defects: four rashid PTL-CAT-001 warnings, footprint-locator thumbnails, items with no `updated`, boilerplate repeated across collections, and thin per-theme narrative. Only 3 of the other 7 areas reach A, and the overall grade needs 5 to rise.

Facts: [facts.json](facts.json). Python reruns with the full dependency set: [python_rerun.json](python_rerun.json). The catalog.json and the Markdown are not yet published, which is expected before publishing and is not a finding.

| Area | Grade | Main reason |
|---|---|---|
| Machine contract | B | rashid 0 errors and 4 PTL-CAT-001 warnings; `collection_mode` codes not defined (F1, F2) |
| Honesty and drift | A | Counts, sizes, quotes and 32 stated outputs all verified; docs are generated and CI checks them weekly |
| Documentation | B | Complete at every level; 7 of 9 collection READMEs lack narrative (F6); one grammar slip (F7) |
| Access | A | All 43 blocks pass against published URLs; cross-collection join, overview groups, reprojection, swath lookup |
| Visuals | B | Good styles and legends; 8 of 9 thumbnails fail "data is the subject" (F3) |
| Organization | A | Mirrors Planet's nine themes, with clean IDs and one consistent level |
| Maintenance | B | Catalog and collections current, provenance and contact present; the 276 items have no `updated` (F4) |
| Concision | B | Three README sections are boilerplate across all collections; AGENTS similarity up to 0.888 (F5) |

## A and A+ requirements not met

A requirements (git, ci, logo, registry) are all met; registry is waived for a submission. They do not apply because the grade is B.

A+ requirements:
- rashid-clean: not met (4 warnings).
- candid: not met (no inappropriate-uses section, no positional accuracy, no mitigations).
- narrative: not met (F6).
- experience: not met (F3).

## Findings

All are minor; there are no invented claims.

- **F1 (machine contract):** PTL-CAT-001 fires on agriculture (44 items), coastal-water-bodies (43), natural-lands (72) and urban (58). Fix: group those items into subcatalogs (by year or continent), or get the rule relaxed for item lists, and record the decision.
- **F2 (machine contract):** "Imaging modes: 5 standard sensitivity, 2 glint, 1 maximum sensitivity." No document says what these modes mean, and Planet's page defines the field only as "Imaging sensitivity mode". Fix: define each value in the root AGENTS.md, or state that Planet does not define them.
- **F3 (visuals):** "The thumbnail is a locator map of the scene footprints, not imagery." In 8 of 9 thumbnails the data covers well under a quarter of the frame, so they fail gate question 2; only rocx2025 passes. Fix: render the card from `overview.tif`, or from one scene's `ortho_visual` COG, so the imagery fills the frame.
- **F4 (maintenance):** None of the 276 items has `properties.updated`. Fix: have `tools/build_catalog.py` write each item's last-changed sync time.
- **F5 (concision):** "Assets of each scene", "License and attribution" and "Provenance" are the same in all 9 READMEs. Fix: replace them with a one-line link to the root README.
- **F6 (documentation):** Seven collection READMEs open with Planet's generic "core imagery data products from Tanager-1 for Fire applications". They never say what the scenes show; for example, fire's January 2025 LA scenes are unexplained. Fix: add a sourced paragraph per theme in `tools/catalog_config.yaml`.
- **F7 (documentation):** "1 of the 44 scenes have". Fix: make the verb agree with a count of 1 in `tools/build_docs.py`.

## What I could not check

- **Python blocks in the collector:** its run of the Python blocks failed because it installed only `xarray`, not `zarr`. This was an environment failure, not a catalog defect. I reran all 32 blocks with xarray, zarr>=3.1, fsspec, aiohttp, requests, dask, pyproj, numpy and duckdb. All exit 0 and print the stated results.
- **Unverified claims:**
  - The compressed size of a pixel-spectrum read ("3 MB"), which I did not measure.
  - CORS and range-request support on Planet's bucket, which I did not request.
- **Data checks:** none were run (no `--rashid-data`), as instructed.
