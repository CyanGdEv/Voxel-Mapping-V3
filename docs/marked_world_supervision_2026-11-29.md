# Marked-world ingestion and exact structural supervision

The user-supplied Drive ZIP downloaded successfully: 10,826,033 bytes, SHA-256
`ccf12cdb64f085cf3a16ee2ce2b6e101f5dbc007f8cc88a10a94ebab1ef90c1d`.
The original archive remains unchanged. It contains one wrapped native world,
`iY8RgrGQZwE=/`, named `Alton Training - Vegetation Historic Terrain`.

The importer removes the wrapper on a separate copy and preserves all 25 world
files byte-for-byte. Two directory entries and one macOS sidecar are excluded
from the normalized container. Original and normalized ZIP CRCs pass.

## Exact registration and placed blocks

The supplied world matches the previously delivered vegetation/historical-terrain
atlas. Within its raw-return view, 17,085 of 17,093 baseline subchunk records are
byte-identical (99.9532%). Changed subchunks are decoded at their actual X/Y/Z
coordinates. All 488 occupied wool markers are independently checked through
Amulet as well as the native palette decoder. Unused palette entries do not
become annotations; white wool slab/double-slab entries have zero occupancy.

| Placed marker | Count | Current semantic treatment |
|---|---:|---|
| Brown wool | 90 | User confirmed ride track. 76 coincide with measured return voxels; 14 occupy previous air. |
| Light-gray wool | 375 | Meaning pending: the user described white wool as ride supports, but no full white wool is placed. |
| Orange wool | 23 | Meaning pending. |
| White wool | 0 | Declared support-marker meaning retained, but no matching occupied blocks exist. |

No light-gray/orange target is silently inferred. The current supervised dataset
therefore contains **76 exact ride-track labels**; 398 colour meanings remain
unconfirmed. Confirmed marker colour specifies a semantic class, not a building
material or permission to label neighbouring returns.

Across all colours there are 317 measured-return relabel positions, 170 additions
into previous air and one marker on a raster/nonreturn surface. The latter is not
promoted into measured point supervision. All 76 measured track positions were
green-concrete source display voxels before annotation. The 14 added track
positions are retained as unmeasured human geometry annotations, separately from
the measured examples.

The block-name audit also finds 29 unmarked green-concrete-to-air edits, making
517 changed block names in total. Their intent is not inferred as a negative
semantic label or measured absence. They survive unchanged in the user-world
copy; their exact coordinates are retained in the annotation bundle.

## Training attachment

`structure_labels.py` and `tools.extract_structure_markers` provide a reusable
native marker importer. It supports modern full wool blocks and explicit legacy
wool colour states; full-block markers are distinguished from slabs and unused
palette entries. It refuses unsupported storage, weak world-reference agreement,
unconfirmed semantics and source-grid mismatches. Reads occur on disposable
copies; source ZIPs are never opened as mutable worlds.

`pack_marker_supervision` attaches the accepted targets to existing measured
centroids and 3-D shape descriptors: linearity, planarity, scattering, roughness,
return count and vegetation/building return fractions. These fractions are noisy
source context, not training targets. All 76 descriptor matches are exact, with
no unmatched labels. Numeric values, validity and source-grid voxel positions
are independently replayed and compared.

`Alton_Reviewed_Track_3D_Supervision.zip` is 4,138 bytes. This is a separate
structural-supervision schema, not an extension of the ground-material labels or
a replacement model. Missing descriptor values retain explicit validity masks.
Overlapping area copies merge rather than multiplying samples; contradictory
labels are withheld.

All examples belong to one marker campaign and a small area. There are no
confirmed reviewed foliage/building negatives or independent validation areas.
No classifier is trained or promoted from this single-class sample, and no
random-point split is presented as geographic validation.

## Native feedback world

`Alton_Confirmed_Track_Feedback.mcworld`: 10,888,498 bytes, SHA-256
`182e447a0cfe19776a4ea5ee8543ceb5e23d6ca4a33bef7429179b992f3d9a16`.

Every one of the uploaded world's 152,029 logical database records is unchanged.
All user wool markings and unmarked deletions are preserved. The derivative adds
one separate 128m-square feedback tile, sourced from grid X=592,Z=400:

- `/tp 52 110 50` visits the added feedback tile.
- `/tp 2952 110 452` visits the original marked area.
- Red concrete in the feedback tile identifies the 76 confirmed measured track
  voxels; orange identifies the 14 human-added, unmeasured track annotations.
  These are diagnostic colours, not final ride construction materials.

The new tile retains all 42,546 original measured crop positions. Its original
raw-source rendering includes unmarked points even where the user deleted them
in their own view; those deletions are not interpreted as reviewed negative
labels. Unconfirmed light-gray/orange markings do not alter this feedback tile.

Complete native verification checks all 16,384 added skin cells, 42,560 display
point voxels and 17,408 heightmap columns including artificial markers. The exact
non-air total is 54,001. Re-extraction, full logical-record comparison and
independent Amulet reopen pass. This derivative has not been Minecraft-client
tested. The original user ZIP, original park and accepted repair preview remain
unchanged; no production repair or neighbouring semantic propagation occurs.

## Validation and reproduction

The 89-test suite passes with five optional native skips. All sixteen tests in
the separate native/marker suite pass. Regressions cover wrapped ZIP safety,
stateful wool colour differences, ignored slabs/unused palettes, additions in
air, unknown colours, source-view registration, exact axes, shared campaign
grouping, overlapping area deduplication and contradictory-label withholding.
The native fixture exercises the actual LevelDB/palette path with a stubbed
independent reader; the real-world trial independently checks every actual
marker with Amulet.

Run `python -m tools.extract_structure_markers` in the pinned native runtime,
passing the marked ZIP, exact published baseline, original raw packed payload,
explicit confirmed-colour JSON and fresh output directory. The resulting JSONL
distinguishes measured semantic supervision from human geometry annotations.
Use `pack_marker_supervision` against the matching audited point descriptors;
keep the campaign group intact. Source identities and output hashes are recorded
in `marked_world_supervision_2026-11-29.json`.
