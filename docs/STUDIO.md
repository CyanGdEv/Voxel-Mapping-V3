# Voxel Mapper Studio · first vertical slice

This is a working desktop development milestone, not a production release. It runs
real reconstruction locally and preserves the existing CLI. Native Java 1.20.4 folder/ZIP export is now available with readback validation.
Bedrock 1.20.50 native export is available with the optional storage component; see
[Bedrock setup](BEDROCK-EXPORT.md). See [Java export](JAVA-EXPORT.md) for
import steps, material assumptions and validation limits. Minecraft game-client
testing and Windows distribution validation remain outstanding.

## Run from source (Windows first)

Install Python 3.11+ and Node.js 22+ from their official distributions. In PowerShell:

```powershell
python -m venv .venv
.\.venv\Scripts\python -m pip install -e ".[studio]"
cd studio/frontend
npm ci
npm run build
cd ../..
.\.venv\Scripts\voxel-mapper-studio
```

On Linux/macOS substitute `.venv/bin/` for `.venv\Scripts\`. Qt WebEngine requires a
working graphics/desktop environment and platform libraries. Tested here on Linux
using Qt offscreen rendering and software WebGL; Windows installer, code signing,
native GPU drivers and Windows credential-vault operation still require validation.
Do not disable the Chromium sandbox for normal desktop use.

## Use

1. On first launch, continue with OpenStreetMap. OS Data Hub key storage is optional;
   its acquisition and connection testing are explicitly unavailable.
2. Search a place and select a result, or navigate the map. Choose Map or Aerial.
3. Click **Select area**, then drag. Drag a corner to resize; drag inside to reposition.
   This development build caps selection at 0.25 km² and generation at 2 million
   attributed voxel records. The preview retains at most 100,000 records.
4. Choose the available layers, target edition, output format, name and reconstruction folder.
   OSM Map API is the default geometry endpoint; Overpass is selectable separately.
   No automatic provider fallback or unbudgeted retry occurs.
5. Start reconstruction. Orbit, pan, zoom, change placement speed or enable cinematic
   orbit. Pausing the preview has no effect on the engine. Engine pause takes effect
   at the next safe batch boundary; acquisition already in flight may finish first.
6. Inspect accuracy findings and the reconstruction folder. `voxels.jsonl` retains
   source/feature identities and potential overlapping records; it is not an exported
   Minecraft world. `quality-report.json` preserves projection, assumptions, source
   licensing and checksum. Raw geometry and input evidence are retained too.
   Java output additionally publishes `java-world.zip` or `java-world/` after readback
   validation, with results recorded in `export-validation.json`. Bedrock native
   output similarly publishes `bedrock-world.mcworld` or `bedrock-world/`.
7. World Library → Reconfigure restores an earlier selection, provider, edition and
   layer settings. Restart an interrupted/failed job using cached source data.
   There is no exact continuation from an interrupted voxel-writing position yet.

Application state uses Qt's platform-specific local application data folder. Custom
output selection persists across restarts. Local SQLite acquisition counters and cache
are under that application's `cache` directory. No premium data is downloaded.

## Requests, privacy and licensing

All acquisition/search attempts reserve local budget before network I/O, including
failed requests and retries. Per-generation, UTC daily and monthly budgets are hard
limits across providers. Counters are also grouped by provider and are not billing
quotas. Cache hits do not reserve requests. Concurrency is one in this milestone.
Setting a budget to zero prevents new requests while still allowing cached data.

Map tiles load directly from CARTO/Esri and are outside the acquisition request budget.
Those services receive tile coordinates and the client IP. Nominatim receives search
queries; OSM/Overpass receives the selected bounds. Geometry generation stays local.
Search is explicit and rate-limited, not autocomplete or bulk geocoding.
Credentials never go in network URLs, manifests, logs or artifacts. OS keys use only
an allowlisted native keyring backend; no plaintext fallback exists. No OS request
is attempted before a proper authenticated adapter is implemented.

OpenStreetMap data is © OpenStreetMap contributors, ODbL 1.0. Review attribution and
derived-database obligations before sharing. Map imagery has its own terms and is
not used as reconstruction input. OS products require dataset-specific permission;
public availability is not a grant of redistribution rights.

## Verify

```powershell
.\.venv\Scripts\python -m unittest discover -s tests -v
.\.venv\Scripts\python scripts/desktop_check.py
# Optional real network integration, downloads public OSM evidence:
.\.venv\Scripts\python scripts/desktop_check.py --live --export --artifacts output/desktop-check
```

The desktop check opens a Qt window and exercises the actual QWebChannel bridge. Live
mode searches Elizabeth Tower, draws a selection with DOM mouse events, starts a
spawned process, checks WebGL initialization and compares displayed records against
the actual quality report. It saves a screenshot and JSON result. Provider outages
fail the check rather than substituting synthetic geometry.

For a Linux CI environment without a display (test only):

```sh
QT_QPA_PLATFORM=offscreen \
QTWEBENGINE_CHROMIUM_FLAGS='--no-sandbox --use-gl=angle --use-angle=swiftshader --enable-unsafe-swiftshader' \
.venv/bin/python scripts/desktop_check.py --live --export --artifacts output/desktop-check
```

## Build an installable Python wheel

```sh
npm ci --prefix studio/frontend
npm run build --prefix studio/frontend
python scripts/bundle_frontend.py
python -m pip wheel . --no-deps --wheel-dir dist
# Install the resulting wheel with the [studio] extra in a clean environment.
```

Bundled frontend assets include local fonts; no runtime font CDN is required. Keep
`package-lock.json` and use `npm ci`. A signed standalone Windows installer is a
subsequent milestone, not supplied by this wheel.

See [architecture and audit](STUDIO-ARCHITECTURE.md) for module boundaries and
remaining exporter, terrain, material, scalability and recovery work.
