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
