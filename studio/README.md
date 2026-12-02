# Voxel Mapper Studio — first vertical slice

Game-style local web shell, deliberately independent from the production exporter.
No external frontend dependencies, no live map or premium requests from the UI.

## Run locally
From the repository root, install the existing GIS and Bedrock extras using
`python -m pip install -e ".[gis,bedrock]"`, then run
`python -m studio.server` and open http://127.0.0.1:8765.

The **Preview printing** action works without GIS packages and renders a 16-second
procedural sample, with a count of the sample columns/blocks represented.
It is not a reconstruction or a benchmark. The actual named-park public builder
is launched in a separate process only after clicking Generate.
The existing public builder requires network access and native dependencies.
Its exact preset grids are authoritative; the display coordinates are approximate.
Export becomes available only after the builder reports a successful archive
roundtrip and the Studio verifies SHA-256 and archive structure.

## Not implemented yet
- Native desktop packaging (Tauri or another shell).
- Live map tiles, address geocoding, aerial layers, precise projected grid mapping.
- Custom bounds or layer filters in the reconstruction engine.
- Java Anvil exporter; edition selector intentionally blocks unsupported exports.
- Secure key onboarding, provider authentication, enforced request budgets.
  The public-only prototype does not collect/store the key or claim budget enforcement.
- Real geometry batch events and GPU chunk preview; Canvas demo uses synthetic terrain.
- Cancel/resume, crash recovery, persistent library indexing and useful per-stage logs.

## Next milestones
1. Extract a common validated generation request and provider budget guard.
2. Add a geocoder and a properly licensed basemap, then align selections to the
   native metre grid. Pass exact bounds and layer policies through the existing pipeline.
3. Stream typed block batches, stage events and counters from the packer/exporter.
   Use instanced or chunk-meshed geometry with real preview counts.
4. Introduce edition-neutral block states and a Java exporter with readback tests.
5. Add OS-native credential storage, verified quota accounting and a Windows package.
