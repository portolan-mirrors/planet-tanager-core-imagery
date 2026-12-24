# Grade: C — Planet Tanager Core Imagery (pre-publish, local catalog)

One contradicted claim decided the grade: the root README calls the quickstart store "1.6 GB", but its `file:size` is 1.87 GB. Under the rubric, one invented claim caps the grade at C. Without it, the lowest area grade would be B, and the grade would be B.

This pass graded the snapshot collected at 2026-12-24T18:29:37Z, which is saved under [`docs/`](docs/). After collection, someone edited the working tree without committing (`tools/build_docs.py`, every README and every `collection.json`). Those edits already fix F1 ("1.9 GB") and F9.

| Area | Grade | Main reason |
|---|---|---|
| Machine contract | B | rashid gives 0 errors and 4 PTL-CAT-001 warnings: flat lists of 20+ items in natural-lands, urban, agriculture and coastal-water-bodies ([facts](facts.json) `/rashid/by_rule/0`) |
| Honesty | C | 53 of 54 checked claims hold. The "1.6 GB store" contradicts `file:size`, and the overview chunk shape description is imprecise |
| Documentation | B | The root docs are excellent. Collection READMEs open with Planet boilerplate and have no known-limitations section or narrative |
| Access | B | All 34 blocks work once zarr is installed, including advanced patterns. The docs never name zarr, and collection blocks state no expected output |
| Visuals | B | Styles are good. Thumbnails are world locator maps where the data is a small share of the frame, fire is mostly empty, and style JSON has no description |
| Organization | A | Nine collections match Planet's nine themes one to one. Shared scenes are documented |
| Maintenance | A | `updated` is current, provenance links point at specific pages, contact is given, and the docs and daily sync are generated and automated |
| Concision | B | The same Planet note is repeated per scene (16 times in rocx2025), and the same paragraphs appear in all 9 READMEs |

## A and A+ requirements not met

- A: all four requirements are met (git, ci, logo, registry waived). They do not apply at grade C.
- A+ `rashid-clean`: not met, because of the 4 PTL-CAT-001 warnings.
- A+ `candid`: not met. The docs name no real applications and no biases with mitigations.
- A+ `narrative`: not met. Collection READMEs are scene tables plus boilerplate.
- A+ `experience`: not met. Thumbnails fail gate question 2 for 8 of 9 collections.

## Findings

1. **F1 (invented, honesty).** Root README line 26: "It fetches about 3 MB of the 1.6 GB store." The store's `file:size` is 1,868,749,072 bytes. Fix: compute the size from `file:size` in `build_docs.py`.
2. **F2 (minor, machine contract).** PTL-CAT-001 on 4 collections. Fix: group their items into subcatalogs, for example by year or continent, or get a rule exemption.
3. **F3 (minor, access).** No document names `zarr`, `fsspec` or `aiohttp`. In a clean environment with xarray alone, all 23 Python blocks fail with "The zarr package is required". My rerun with those packages installed passed all 23 and matched every stated output. Fix: add a pip install line and an explicit `import zarr`.
4. **F4 (minor, access).** Collection quickstarts and recipes print a result without saying what it should be. Fix: have `build_docs.py` write "It prints `...`" after each block.
5. **F5 (minor, visuals).** Seven global locator-map thumbnails and the mostly empty fire thumbnail fail gate question 2. Fix: reframe fire on its southern California cluster, and either note the locator-map framing for the global collections or use an RGB quicklook.
6. **F6 (minor, visuals).** None of the 31 style JSON files has a description in `metadata`. Fix: copy each style asset's description into its style JSON.
7. **F7 (minor, documentation).** Collection READMEs have no "Known limitations" section and no narrative about what each theme's scenes show. Fix: generate both.
8. **F8 (minor, concision).** Repeated notes and paragraphs, with a similarity peak of 0.885. Fix: group identical notes into one bullet, and link to the root sections instead of repeating them.
9. **F9 (minor, honesty).** "chunks of (1 band, 256, 256)" is inaccurate: the published inner chunks are 4x `[1,256,236]` and 8x `[1,130,118]`. Fix: keep the uncommitted rewording, and test it.
10. **F10 (minor, drift-prone).** "about 3 MB", "1 to 2 GB" and "1040 by 943" are typed by hand. Fix: compute or test them.

Evidence for each finding is in [report.json](report.json).

## Not checked

- I did not measure the bytes fetched for one pixel spectrum.
- I did not check the `good_wavelengths` "two runs" claim, or that reflectance goes below 0.
- I did not check data assets, because rashid ran with `--no-data`.
- The collector marked the 23 Python failures as code failures, but they come from the missing zarr package. Its environment-error pattern does not match xarray's wording. I reran the blocks with zarr installed.
