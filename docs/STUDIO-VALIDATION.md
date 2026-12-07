# Validation · 2 December 2026

## Current Windows executable milestone

The Windows x64 build completed and all 55 unit tests passed on Windows Server
2022. The single-file executable passed its actual frozen Qt bridge and spawned
Java/Bedrock exporter checks. Its AMD64 PE GUI format and SHA256 were verified
after downloading the artifact. See [the exact build report](WINDOWS-BUILD-VALIDATION.json).
The build is unsigned; native GPU coverage and actual Minecraft imports remain
unverified. Source build changes also fix Windows SQLite handle cleanup.

## Previous Bedrock export milestone

All 54 tests pass with native storage installed. The actual Qt map-to-Bedrock flow
produced a native .mcworld with 21,464 blocks across 69 chunks. An independent
Node LevelDB / Prismarine reader matched every chunk and typed state digest. A
separate synthetic fixture checked 84 non-air blocks and 24 secondary liquid cells.
The optional storage package built from BSD LevelDB and bundled zlib sources. It
contains no Amulet runtime dependency. Actual Bedrock import and Windows builds
remain unverified. See [BEDROCK-EXPORT.md](BEDROCK-EXPORT.md).

## Previous Java export milestone

All 35 automated tests pass. Native Java 1.20.4 folder and ZIP export now pass
archive integrity, chunk readback and block-state/digest checks. The real desktop
flow produced 21,464 composed blocks across 69 chunks from 22,116 OSM voxel records.
The separate Prismarine Anvil reader independently matched every chunk digest.
An additional synthetic registry fixture checked all 270 supported state assignments
(269 non-air blocks plus air) against Prismarine’s Minecraft block registry.
The Qt map-to-export flow passed with no JavaScript errors. See
[JAVA-EXPORT.md](JAVA-EXPORT.md) for import steps and exact validation scope.
Minecraft game-client execution, Bedrock export and Windows distribution remain
unvalidated or unavailable.

## Historical first desktop milestone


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

At the initial desktop milestone, no native Minecraft world was produced. Native Anvil,
LevelDB, edition block-state registries, independent chunk readback, OS data
acquisition, surveyed reconstruction accuracy, Windows packaging and million-block
UI benchmarks were unvalidated or unimplemented then. Java export and its state
registry/readback are now implemented as described above; other gaps remain. See
STUDIO-ARCHITECTURE.md.
