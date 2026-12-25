# Grade: B (pass 5, local catalog)

**B.** This pass follows the scene map images, the new overviews and the contact sheets (issue #1). The facts match pass 4: rashid finds 0 errors and the same 4 PTL-CAT-001 warnings, all 155 links resolve, no claim check fails, and no thumbnail is likely blank.

The grade stays at B. Visuals is still B, because two thumbnails fail the visual gate, so 4 of the 7 areas other than the lowest are A, and the rubric needs 5 to raise the grade.

Facts: [facts.json](facts.json). Python reruns with the full dependency set: [python_rerun.json](python_rerun.json). Findings with evidence and the rubric computation: [report.json](report.json).

| Area | Grade | Main reason |
|---|---|---|
| Machine contract | B | 0 errors and 4 PTL-CAT-001 warnings, as in pass 4 (F1). Every item has a `visual` COG, and `item_assets.visual` describes it. |
| Honesty and drift | A | The new claims in `catalog/AGENTS.md` ("Map images and overviews") are supported. The band choice quotes Planet's Tanager Product Specification, Table 3-D, and the stretch values and pixel sizes match `tools/catalog_config.yaml` and the asset `gsd`. |
| Documentation | B | Unchanged from pass 4 (F3, F6, F7). The map images are now documented at the root and in each collection README. |
| Access | A | The collector's 32 Python failures are the same zarr ImportError as in pass 4, an environment error. Rerun with the repo venv, all 32 exit 0 (python_rerun.json), and `tests/test_queries.py` ran all 43 blocks against the published data with their stated outputs checked: 0 failures. |
| Visuals | B | Every item has a true-colour `visual` COG, and the overviews are legible true-colour mosaics at 120 m (60 m fire, 45 m rocx2025). 6 thumbnails are now 3x2 contact sheets of scene crops, and rocx2025's footprints fill its frame. snow-ice (a world map with a few dots) and fire (a mostly empty frame) still fail "data is the subject" (F2). |
| Organization | A | Unchanged. |
| Maintenance | A | The daily sync re-renders, re-mosaics and stamps a collection when its render settings change. |
| Concision | B | Unchanged from pass 4 (F4). |

## Findings

- **F1, F3, F4, F6 and F7:** as in pass 4, with locations and figures from the pass 5 snapshot in report.json (F6 is now at root AGENTS.md line 168; README similarity peaks at 0.793).
- **F2 (visuals), partly fixed:** 7 of 9 thumbnails now pass; snow-ice and fire are still locator maps. Fix: add a contact-sheet layout for collections with fewer than six usable squares, such as a 2x1 grid.

## What I could not check

- The published scene images and overviews: they are not published yet, so they were checked locally only.
- Registry: not looked up for the local tree; moot at B.
- Data checks: not run (`--no-data`), as in pass 4.
