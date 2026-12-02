# Milestone validation · 2 December 2026

Environment: Linux, Python 3.12, Node 24, PySide6 6.12.1. Windows has not been
executed here. Headless Qt used software WebGL; this is not a native GPU benchmark.

* All 19 unit/integration tests pass, including the original four engine tests.
* Frontend production build passes. Vite reports a large bundle; code splitting
  remains a future optimisation. Dependencies and font licences are bundled.
* Python wheel builds with the HTML, JS, CSS, fonts and licence notices included.
* Qt desktop integration passed with no JavaScript console errors. It performed
  a genuine Nominatim search for Elizabeth Tower, clicked the result, dragged a
  rectangular selection and started a spawned local worker via QWebChannel.
* The live run wrote **22,116 attributed voxel records**; the displayed record
  counter matched `quality-report.json`. A WebGL canvas rendered source blocks.
* The report preserved **122 accuracy findings** and **4 skipped OSM relations**.
  Footprint extrusion and missing elevation/height evidence remain limitations.
* Repeating the same desktop flow reused the acquisition cache. The full voxel
  checksum was unchanged: `ec1f171020844e0e4474fec88cebee9d7f735635aa4d66e9ae8d175aba2ffa27`.
* Earlier isolated pipeline validation on a slightly different Westminster box
  generated 25,979 real OSM records; this is separate from the desktop result.

The live check can fail when public services are unavailable. In this environment
Overpass returned HTTP 406, with alternative mirrors returning 429. The separately
selected OSM Map API succeeded. No synthetic fallback or fabricated world data was
used in the real-data checks. Synthetic geometry is confined to labelled unit tests.

No claim is made that these results are Minecraft-importable worlds. Native Anvil,
LevelDB, edition block-state registries, independent chunk readback, OS data
acquisition, surveyed reconstruction accuracy, Windows packaging and million-block
UI benchmarks remain unvalidated or unimplemented. See STUDIO-ARCHITECTURE.md.
