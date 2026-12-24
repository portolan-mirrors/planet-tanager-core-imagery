# Catalog grades

Each `passN/` directory holds one run of the Portolan catalog-grader skill on the local catalog tree before publishing:

- `report.md` and `report.json`: the grade and its findings.
- `facts.json`: the facts the collector gathered.
- `docs/`: the snapshot of the documentation that was graded.
- `python_rerun.json`: the grader's rerun of the Python examples, where it made one.

The grader's copies of the thumbnails and the logo are not kept. They duplicate files in `catalog/`.

The reports are kept exactly as the grader wrote them. Corrections to their wording are listed here instead.

## Errata

- `pass2/report.md`, Honesty row: it says "32 stated outputs all verified". At that commit, 30 of the 32 Python blocks stated their output; the reprojection and nearest-pixel examples in `catalog/AGENTS.md` did not. Both state their output now, and `tests/test_queries.py` fails any block that states none.
- `pass2/report.json`, finding F6: it gives Malibu as an example of the January 2025 fire scenes. In `catalog/fire/README.md`, Malibu is listed for 2024-12-15 and 2025-09-20, and the 2025-01-23 scenes are labelled Los Angeles County and the Unincorporated Santa Monica Mountains.
- `pass2/report.md`, the heading "A and A+ requirements not met": all A requirements were met, as the paragraph under the heading and `a_requirements.met` in `report.json` say. Only the A+ requirements listed there were unmet.
