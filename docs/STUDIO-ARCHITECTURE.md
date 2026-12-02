# Studio milestone and repository audit

Baseline: the repository at 3.1 contains `cli.py`, a local AEQD projection,
Shapely clipping/buffering and footprint extrusion, Overpass acquisition, streamed
attributed voxel records and quality reports. It has no terrain, material inference,
Minecraft exporter, API key management or desktop application. Existing CLI behavior
and strict accuracy checks remain supported. No surveyed accuracy is claimed.

## Boundaries

* `voxel_mapper.cli.build`: existing reconstruction; optional batch event callback
  and cooperative cancellation are additive. World scale remains one metre.
* `voxel_mapper.studio.acquisition`: OSM Map API / Overpass / Nominatim access, SQLite request budgets,
  cache and attribution. Counters are local attempts, never provider quota balances.
* `voxel_mapper.studio.jobs`: spawn workers, durable job manifests/event journals,
  generation and bounded preview batches. No credentials cross the worker boundary.
* `voxel_mapper.studio.desktop`: Qt WebEngine and QWebChannel. No listening HTTP
  server, no remote access to native slots. External navigation is blocked.
* `studio/frontend`: bundled Leaflet/Three.js frontend. Public map imagery is
  loaded directly by the renderer; its requests are separately disclosed.
* `voxel_mapper.studio.exporters`: canonical blocks and edition adapter contract.
  Java 1.20.4 serialization and validated publication now live in `java_export.py`.
  `block_store.py` composes overlaps on disk; `palette.py` validates canonical Java
  states and records feature-kind materials as inferred. `bedrock_export.py`,
  `bedrock_codec.py` and `bedrock_palette.py` implement the separate Bedrock
  1.20.50 LevelDB/.mcworld path. Its optional BSD/zlib storage component is a
  separate platform wheel under `native/bedrock_storage`, accessed through
  `bedrock_storage.py`. Capability checks gate Bedrock before acquisition.
  A voxel artifact alone is never called a Minecraft world.

Qt WebEngine supplies hardware accelerated Chromium on Windows, macOS and Linux.
Windows packaging/signing and actual Minecraft client import testing remain
subsequent work. Java import
and material/coordinate policies are documented in JAVA-EXPORT.md.
Generation runs in a spawned process; the Qt event loop only drains bounded batches.
Visualization sampling is independent of the full voxel artifact. Pause is cooperative
at batch boundaries. Interrupted jobs retain evidence and can restart using cached
acquisition; exact partial-stage continuation is not implemented.

## Explicit milestone limits

Only building footprints, paths, parking, water footprints and generic structures
are available. Roof reconstruction, depths, terrain, trees, bridges, underground and
material verification are unavailable. Water is a footprint extrusion, not measured
depth. Preview colors indicate feature kinds, not verified material assignments.
OS Data Hub keys can be saved in the native credential vault, but OS acquisition and
connection testing are not yet implemented; saving a key never indicates connectivity.
Public OSM works without keys. Approximate drafts preserve assumptions in reports.
Licensing remains source-specific: OSM attribution and ODbL obligations must be
reviewed before redistribution. OS premium data is not acquired by this milestone.

Preview meshes use chunk/feature-kind instancing, bounding-sphere frustum culling and a
100,000-block sample cap. Full-world meshing/LOD and million-block benchmarks remain
work; no claim of production readiness is made for this first slice.
