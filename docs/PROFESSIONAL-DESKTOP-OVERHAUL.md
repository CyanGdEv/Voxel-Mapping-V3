# Professional desktop overhaul — milestone A

Base: pinned Phase 55 Windows port d6509596e9e5781d9a69001afac6d0a636f4b6e5. No changes to upstream reconstruction or policy hashes. No public release replacement.

## Implemented
- Offline private parity comparator: `python -m voxel_mapper.studio.parity REFERENCE_PACKED CANDIDATE_PACKED --report PRIVATE_REPORT.json`. Use authorised identical source receipts and policies. Validates packed checksums, registration, palette, spawn, array inventories and every composed voxel; does not claim physical accuracy or source equivalence on its own.
- Streaming exact LevelDB record comparison instead of two complete in-memory snapshots for cold export archive validation. Full independently decoded voxel and heightmap readback retained; prior-world reuse still uses a snapshot. Stage timings recorded in native report.
- Preview stops issuing work ticks or drawing frames when hidden/idle, resumes on demand. Full placement stream remains unchanged. No claim of 60 FPS or 10–20 second whole-park reveal.
- Windows build workflow enabled for this branch, with no publishing.

## Release gates
1. Authorised same-area baseline and port comparison (source receipts, packed arrays, composed blocks, exported states, in-client inspection). No paid calls in CI.
2. Measure cold/warm runtime, stage timings, process-tree peak RAM, disk writes, idle CPU, frame time on a representative 16 GB Windows laptop.
3. Full reconstruction profile for buildings, trees, rides distinct from inspection policies. Preserve existing audited phase while testing new profile; no inferred source claims.
4. Bounded compressed surface preview and adaptive cinematic playback without changing export.
5. Native desktop shell prototype, keyboard/accessibility, native dialogs, installer, code signing, versioned updates, crash recovery and dependency licence review. Qt Quick/QML migration is an architectural candidate, not completed.
6. Native Java parity and client testing.
Targets: 5 s startup, 60 FPS interactive, under 6 GB typical peak RAM, 10–20 s reveal. These are goals, not measured results.

## Milestone B — bounded preview transport
Phase 55 live previews now sample at most a central 6 × 6 chunk patch (96 × 96 m), up to 2,048 real composed cells per selected chunk, 73,728 total. Column tops are retained first; exposed side/upper cells fill the remaining budget deterministically. The cut boundary and omitted interiors are not reconstructed for display. This is deliberately not a full-world viewer. The original full voxel count is independent of the displayed sample count. Storage uses 8 bytes/cell instead of 16, and optionally deflates each page in transit when the browser supports bounded decompression. Legacy full-record jobs remain replayable. Native exporter, reconstruction and full readback are unchanged. 10–20 s animation and full-world LOD remain unbenchmarked targets; this is a bounded sample, not a guarantee of all geometry being printed in that time.

## Milestone B2 — whole-area overview
New Phase 55 jobs use a v3 compact stream, covering the complete aligned selection with area-adaptive 1, 2, 4, 8 or 16 m tiles (maximum 65,536). Each occupied tile chooses an actual non-air column nearest its centre and uses its top voxel material and height; empty tiles stay absent. GPU instancing draws thin tiles, not invented filled columns. The overview intentionally loses fine features at coarse resolution and cannot represent caves, overhangs or exact walls. It is not camera-dependent LOD yet. Playback targets 16 seconds at normal speed once data is available, but streams during export and may take longer. Counts are visual tiles, distinct from native blocks. Original v1/v2 replays remain supported; custom textures apply to detailed replay, not simplified overview. No exporter or upstream reconstruction policy changes. Real GPU and park-scale benchmarks remain required.

## Large-world milestone L1
The single-region engine still has a hard 4 million-cell native cap; EA source requests and expected-volume spools have independent caps. No limits are silently removed. New offline planner partitions chunk-aligned BNG bounds into disjoint 1024 m core regions, with clipped 64 m evidence-context halos. Every core chunk has one owner and global X/Z offsets; context is never an export region. Exact planning from the desktop uses cached OSTN15 (no paid requests), and oversized selections expose a Plan large world action while Generate stays disabled. CLI: `python -m voxel_mapper.studio.large_world WEST SOUTH EAST NORTH --output plan.json` (aligned BNG metres). Up to 4096 planned regions; this is not a supported generation size. Remaining blockers: common vertical datum/offset, region-specific source completeness and cache, cross-region feature identity and seam tests, private bounded staging, global single LevelDB/Anvil writer, per-region verification and final archive audit, disk/monetary preflight, checkpoint/resume. Independent worlds cannot simply be concatenated. No actual larger world export in L1.

## Large-world milestone L2 — offline assembly
Experimental sequential scheduler over **already prepared** region context packs. Each input pack must have exact BNG registration, matching native palette and -32 m vertical offset. Global backing base is the minimum valid regional base. Core ownership is unique; overlapping context chunk content hashes must agree, or the build fails closed. The original composer is not modified. Phase 55 uses local-coordinate-dependent material/structure patterns and contextual reconstruction, so real overlap equality is not yet guaranteed. The assembler does not reconcile or conceal mismatches.

One private native LevelDB with global chunk coordinates; synchronous writes and transactional SQLite region checkpoints; source checksums bind resume to the same inputs. Recompose every core chunk and independently read all 24 native sections plus heightmaps from the extracted final archive. Exact streaming record comparison retained; no whole-world voxel spool. Disk checks are conservative staging checks, not a complete disk forecast. Interrupted region writes replay idempotently; a crash can leave an exclusive lock requiring manual review. Keep packs and staging private; derived exports require appropriate licences. CLI:
`python -m voxel_mapper.studio.regional_world plan.json private-region-packs private-staging world.mcworld`
Each region subfolder contains park.json and park.npz. No API calls or desktop large-area generation enabled. Synthetic native assembly/resume test uses two regions, eight chunks. Live acquisition, source cache sharing, globally stable material seeds, cross-region reconciliation, cost preflight and real-site tests remain release gates.
