# Scoped paving colour trial — 29 November 2026

Implemented `tools.audit_path_colours` on the existing geographically registered Mutiny Bay archive, reusing surveyed MasterMap polygons and reviewed paving labels. It measures median and 10th/90th percentile observed RGB separately by polygon, reviewed class and source lineage. No material is inferred from colour.

Real trial: 2,389 unique reviewed paving pixel centres; zero conflicting duplicate centres; colour observations in eight surveyed polygons. Overlapping chips from the same source are counted once. Any disagreeing duplicate RGB/label is withheld entirely. Polygon holes are respected by geometric point containment. No new labels or world blocks were changed.

Private outputs: `/workspace/evidence/path-colour-sources-2026-11-29/reviewed-observations/report.json` and `swatches.html`. Raw images and Premium geometry are not committed. Source archive SHA256: cb528ddcc82639dfaa853ba9307727df559767bc45cc039a96a997665678fc73.

Reproduce with `python -m tools.audit_path_colours --archive ARCHIVE.zip --survey SURVEY.geojson --output FRESH_DIRECTORY`.

These are uncalibrated image colours, affected by shadows, weathering, moisture and camera processing. They verify observation scope only. The input archive has BNG registration; upstream capture date and imagery rights remain to be verified. No full-park colour coverage or physical reflectance accuracy is claimed. Colour transitions and representative dry/unshadowed samples need review before palette application.

Source leads to extend coverage:

- [Supplier project record](https://www.externalworksindex.co.uk/entry/133589/Addagrip-Terraco/Porous-resin-bound-walkway-Alton-Towers/): Monorail–Galactica walkway uses Trent/Autumn Toffee blends and a black/white crossing. Historical installation; current condition and exact boundaries need alignment.
- [KBI 2022 installation report](https://www.kbiuk.co.uk/post/what-links-dinosaurs-nurseries-and-cbeebies-kbi-of-course): CBeebies extensions use Flexistone/Flexiglass. No exact Alton colour blend established. The Stone Age Bronze description elsewhere on that page belongs to Edinburgh Zoo and must not be assigned to Alton.
- [PMP case studies](https://www.pmpsurfacing.co.uk/company-case-studies): CBeebies Hotel resurfacing; hotel location must remain distinct from theme-park pathways.

Nine targeted tests passed (colour duplicate conflict, polygon evidence and deterministic material patterns). Existing unrelated surface-mesh work remains outside this commit.
