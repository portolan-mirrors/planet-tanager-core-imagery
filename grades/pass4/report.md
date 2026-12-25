# Grade: B (pass 4, local catalog)

**B.** The new `pmtiles` and `footprints` assets are correct. rashid no longer needs PTL-AST-009, and every new claim checks out locally. The grade stays at B because nothing else moved: four areas are still B for the pass-3 reasons. Only 4 of the other 7 areas are A, and the overall grade needs 5 to rise.

Facts: [facts.json](facts.json). Python reruns with the full dependency set: [python_rerun.json](python_rerun.json). Findings with evidence: [report.json](report.json).

| Area | Grade | Main reason |
|---|---|---|
| Machine contract | B | rashid shows 0 errors and 4 PTL-CAT-001 warnings (F1). The new assets are fully described. |
| Honesty and drift | A | About 115 claims checked, all supported. Counts are generated, and CI checks the stated outputs weekly. |
| Documentation | B | Complete at every level. 7 of 9 collection READMEs lack theme narrative (F3), the glint statement is uncited (F6), and no recipe reads footprints.parquet (F7). F5 is fixed. |
| Access | A | All 43 blocks pass against published URLs, including advanced patterns. |
| Visuals | B | Good styles, distinct palettes and valid legends. 8 of 9 thumbnails fail "data is the subject" (F2). |
| Organization | A | Mirrors Planet's nine themes at one level, with clean IDs. |
| Maintenance | A | `updated` set at every level, plus provenance links, a contact, navigation links and generated docs. |
| Concision | B | Three README sections are boilerplate across all 9 collections, and AGENTS.md similarity reaches 0.89 (F4). |

## A and A+ requirements not met

The grade is B, so the A requirements do not change it:
- git, ci and logo are met.
- registry is not met, because the catalog is not yet registered. A registry-submission review would waive it.

These A+ requirements are not met:
- rashid-clean: there are 4 warnings.
- candid: there is no section on inappropriate uses, no positional accuracy figure and no bias mitigations.
- narrative: see F3.
- experience: see F2.

## Findings

All findings are minor, and there are no invented claims.

- **F1 (machine contract):** PTL-CAT-001 fires on agriculture (44 items), coastal-water-bodies (43), natural-lands (72) and urban (58). Fix: group those items into subcatalogs, or get the rule relaxed for item lists and record the decision.
- **F2 (visuals):** "The thumbnail is a locator map of the scene footprints, not imagery." Only the rocx2025 thumbnail passes. Fix: render each card from `overview.tif` or from a scene's `ortho_visual` COG.
- **F3 (documentation):** Seven READMEs open with Planet's generic "core imagery data products from Tanager-1 for ... applications" and never say what the scenes show. Fix: add a sourced theme paragraph for each one in `tools/catalog_config.yaml`.
- **F4 (concision):** The sections "Assets of each scene", "License and attribution" and "Provenance" repeat in all 9 READMEs. Fix: replace them with a one-line link to the root README.
- **F6 (documentation):** "methane studies use it offshore" (root AGENTS.md, line 152) has no citation. Fix: cite the two ghg-plumes glint scenes or a published study.
- **F7 (documentation, new assets):** footprints.parquet is listed in the layout and in each README, but none of the 43 code blocks reads it. Fix: add one DuckDB spatial recipe on it, such as the scenes that contain a point, and test its stated result once the file is published.

## What I could not check

- **The published footprints.parquet:** the file is not published yet, so its public URL was not checked. I checked it locally instead:
  - It is GeoParquet 1.1 with a bbox covering column.
  - In all 9 collections, its rows equal `table:row_count`, the item count and the `items.parquet` row count.
  - In 276 of 276 rows, the geometries are `ST_Equals` to the items' geometries, and cloud, mode and quality match.
  - For all 18 new assets, `file:size` and `file:checksum` match the files.
- **The PMTiles attributes:** I did not decode any tiles. The claim that the PMTiles carry the same attributes rests on the shared `footprint_props` in `tools/build_visuals.py`.
- **Python blocks in the collector:** all 32 failed with an `ImportError`, because zarr was missing. That is an environment failure. Rerun with the repo venv (zarr 3.5.0), all 32 exit 0 and print their stated results.
- **Registry:** the collector skips the lookup for a local tree, and I did not check the registry again this pass.
- **Data checks:** not run (`--no-data`), as instructed.
