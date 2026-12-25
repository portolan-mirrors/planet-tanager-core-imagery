# Grade: B (pass 5, local catalog)

**B.** This pass follows the scene map images, the new overviews and the contact sheets (issue #1). The facts match pass 4: rashid finds 0 errors and the same 4 PTL-CAT-001 warnings, all 155 links resolve, no claim check fails, and no thumbnail is likely blank. Visuals improves, but the grade stays at B because the other B areas did not change.

Facts: [facts.json](facts.json).

| Area | Grade | Main reason |
|---|---|---|
| Machine contract | B | 0 errors and 4 PTL-CAT-001 warnings, as in pass 4 (F1). Every item has a `visual` COG, and `item_assets.visual` describes it. |
| Honesty and drift | A | The new claims in `catalog/AGENTS.md` ("Map images and overviews") are supported. The band choice quotes Planet's Tanager Product Specification, Table 3-D, and the stretch values and pixel sizes match `tools/catalog_config.yaml` and the asset `gsd`. |
| Documentation | B | Unchanged from pass 4 (F3, F6, F7). The map images are now documented at the root and in each collection README. |
| Access | A | Unchanged. The collector's 32 Python failures are the same zarr ImportError as in pass 4, an environment error. |
| Visuals | A | 6 of 9 thumbnails are now 3x2 contact sheets of true-colour scenes, and the data is the subject. snow-ice, fire and rocx2025 keep locator maps, because they have too few well-imaged centre squares. The overviews are legible true colour at 120 m (60 m fire, 45 m rocx2025). |
| Organization | A | Unchanged. |
| Maintenance | A | The daily sync re-renders, re-mosaics and stamps a collection when its render settings change. |
| Concision | B | Unchanged from pass 4 (F4). |

## Findings

- **F1, F3, F4, F6 and F7:** as in pass 4.
- **F2 (visuals), partly fixed:** the snow-ice, fire and rocx2025 thumbnails are still footprint maps. Fix: add a contact-sheet layout for collections with fewer than six usable squares, such as a 2x1 grid.

## What I could not check

- The published scene images and overviews: they are not published yet, so they were checked locally only.
- Registry and data checks: skipped, as in pass 4.
