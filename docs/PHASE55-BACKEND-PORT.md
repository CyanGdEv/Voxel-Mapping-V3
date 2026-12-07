# Phase 55 desktop backend port

The earlier EXEs were built from the foundation on `main`; they were not equivalent to the advanced reconstruction pipeline. This branch corrects the engine selection rather than presenting Terrain 50 as a quality-equivalent substitute.

## Authoritative source

The reconstruction baseline is `codex/phase55-lidar-surface-features` at `2c1762e70d0caeb4236ba0eeb7b3f004b21f4ed7`. `packaging/phase55-source.json` records original SHA256 values for 335 source, configuration, test and reference files. Reconstruction and configuration remain unchanged. Three tests have separately hashed Windows resource-lifetime/permission adaptations; their original hashes remain recorded. Tests enforce those identities. The original small CLI is retained for explicit legacy compatibility, and is not the full desktop engine.

The desktop adapter invokes `tools.build_os_park.run`. It retains the production switches for LiDAR intensity, expanded surveys, material completion, extra sources, connected materials, held-out calibration and explicit area corrections. EA native 1m DTM and DSM, OSTN15 coordinate accuracy, MasterMap geometry, NGD overlays, source/path audits and provenance remain in the original processing code. The original production preset's tree-free and building-guide settings remain unchanged; enabling a different reconstruction policy must be explicit, not a packaging side effect. No missing trained checkpoint is invented or silently substituted; the pinned production source explicitly excludes previous models.

The GUI defaults to the full engine. Legacy preview is a visibly separate lower-detail option. Full-engine failures never invoke the legacy worker. Unsupported Java output is rejected for the full backend because the pinned pipeline has a Bedrock-native palette, including shapes without a proved Java equivalent. The legacy Java exporter remains available in explicit legacy mode. Full-backend Java parity remains unfinished.

## Native storage port

The upstream native writer imports Amulet Core 1.9.49. Its published licence requires purchase; the user has not confirmed a distributable licence. It is excluded from the EXE. No Amulet code is copied into the replacement.

`phase55_native.py` consumes the unchanged `chunk_volume` output directly, preserving all 88 native palette entries and typed states. It uses the existing independent LevelDB binding and LE NBT codec. Full air-inclusive voxel arrays are spooled once and compared against reopened native chunks after archive extraction. Heightmaps, archive records and incremental reused chunks are checked too. Publication follows successful validation. Bedrock target metadata is 1.21.120, matching the source pipeline. Game-client compatibility and equivalence to an earlier real-site export are not certified by these checks.

## Desktop transport and packaging

The worker retrieves credentials from the native vault. Original OS query-key parameters are moved into HTTP headers before request preparation. Every Requests adapter send, including redirects, reserves the locally configured budget first. Credentials cannot follow a redirect to another host. Existing user budgets are preserved; full acquisition may require a larger explicitly configured cap than the old preview.

The frozen build includes NumPy, Rasterio/GDAL, SciPy, scikit-learn, LAS/LAZ support, OpenCV and the original policies. SciPy is no longer excluded. Internal Python helper invocations use frozen spawn workers rather than launching the EXE with `-c`. External bulk-file transports such as DuckDB/S3 have distinct instrumentation limits and must not be represented as exact provider-reported API quota counters.

API setup checks MasterMap WFS and NGD metadata, rather than treating an OS Maps-only key as sufficient. These checks do not prove dataset coverage, account billing entitlement or complete generation; the backend performs its original acquisition and audit checks.

## Evidence and remaining release gates

- Imported backend and desktop regression tests pass with available dependencies. Amulet-specific tests remain skipped because that runtime is not licensed/bundled.
- All 88 palette entries pass typed-state roundtrip tests; unchanged chunk reuse retains full-volume verification.
- A synthetic 1m DTM/DSM reconstruction exercises the original preparation path and produces 4 validated chunks with 64 DSM roof cells.
- A live test retrieved genuine EA 1m DTM and last-return DSM for a 32×32 m Alton envelope. With explicitly synthetic test geometry it produced 16,514 non-air blocks and checked 40,960 air-inclusive cells. This is elevation/export evidence, not a surveyed real-site geometry benchmark.
- The Windows candidate must pass its frozen full-backend diagnostic before delivery.
- A complete same-area comparison with authorised OS/NGD/LiDAR inputs and a prior advanced-backend world is still required before claiming end-to-end quality parity. No private provider key or premium source bundle is available in this workspace. A new candidate must not replace the published release under a parity claim until those checks pass.
