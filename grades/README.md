# Catalog grades

Each `passN/` directory holds one run of the Portolan catalog-grader skill on the local catalog tree before publishing:

- `report.md` and `report.json`: the grade and its findings.
- `facts.json`: the facts the collector gathered.
- `docs/`: the snapshot of the documentation that was graded. The root README and AGENTS.md are under `docs/root/`, and a report path `docs/README.md` or `docs/AGENTS.md` means that file. Links inside the snapshots are left as they were in the catalog, so relative links to the root documentation (`../README.md`) do not resolve inside the snapshot.
- `python_rerun.json` (passes 2 to 4): the grader's rerun of the Python examples with every dependency installed. Pass 1 also reran them, but kept no file; its report.json, finding F3, gives the result.

The grader's copies of the thumbnails and the logo are not kept. They duplicate files in `catalog/`.

The reports are kept exactly as the grader wrote them. Corrections to their wording are listed here instead.

## Errata

- `pass2/report.md`, Honesty row: it says "32 stated outputs all verified". When pass 2 was graded, 30 of the 32 Python blocks stated their output; the reprojection and nearest-pixel examples in `catalog/AGENTS.md` did not. Commit 3bc297b added their stated outputs and made `tests/test_queries.py` fail any block that states none.
- `pass2/report.json`, finding F6: it gives Malibu as an example of the January 2025 fire scenes. In `catalog/fire/README.md`, Malibu is listed for 2024-12-15 and 2025-09-20, and the 2025-01-23 scenes are labelled Los Angeles County and the Unincorporated Santa Monica Mountains.
- `pass2/report.md`, the heading "A and A+ requirements not met": all A requirements were met, as the paragraph under the heading and `a_requirements.met` in `report.json` say. Only the A+ requirements listed there were unmet.
- `pass3/report.json`, finding F5: the agriculture README's "1 of the 44 scenes have" was corrected to "has" in the commit that added pass 3.
- `pass4/report.json`, finding F4: its evidence gives the README similarity as 0.785, the pass 3 figure. The maximum `readme_similarity` in `pass4/facts.json` is 0.787 (energy-mining and fire). The finding and the grade are unchanged.
