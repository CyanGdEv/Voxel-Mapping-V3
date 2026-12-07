# Marked-world ingestion and confirmed structural supervision

The supplied Drive ZIP downloaded successfully: 10,826,033 bytes, SHA-256
`ccf12cdb64f085cf3a16ee2ce2b6e101f5dbc007f8cc88a10a94ebab1ef90c1d`.
The original remains unchanged. One wrapped native world is normalized on a
separate copy, preserving all 25 world files byte-for-byte and excluding two
directory entries and one macOS sidecar.

## Confirmed marker meanings and registration

The saved world matches the published vegetation/historical-terrain atlas:
17,085 of 17,093 raw-view baseline subchunks are byte-identical (99.9532%).
Every one of the 488 occupied wool markers is independently checked through
Amulet and the native palette decoder. Unused palette entries, including white
wool slabs with zero occupancy, do not become annotations.

| Marker | User-confirmed meaning | Placed | Measured-return labels | Additional annotations |
|---|---|---:|---:|---:|
| Light-gray wool | Ride supports | 375 | 225 | 149 in previous air; 1 on a nonreturn/raster surface |
| Brown wool | Ride track | 90 | 76 | 14 in previous air |
| Orange wool | Queue line | 23 | 16 | 7 in previous air |
| White wool | Initially described as supports | 0 | 0 | 0 |

There are 317 exact reviewed semantic labels, 170 additions into previous air,
and one nonreturn-surface annotation. All placed colours are now confirmed.
Unmeasured positions remain separate from observed-return supervision. Colour
specifies semantics, not material, track width, queue width or nearby labels.
Of the measured labels, 316 replace green-concrete source display voxels and one
queue label replaces a magenta mixed-class voxel.

The user also removed 29 unmarked green-concrete blocks, for 517 changed block
names in total. Their intent is not inferred as negative labels or measured
absence. All deletions and wool blocks survive unchanged in the user-world copy.

## Reusable intake and training attachment

`structure_labels.py` and `tools.extract_structure_markers` read modern full wool
blocks and explicit legacy colour states. They reject unsupported storage,
weak reference agreement and unconfirmed semantics. Original ZIPs are never
opened as mutable worlds. Exact source-grid positions, source-cell BNG centres,
before-blocks, states, source hashes and coordinate-frame metadata are retained.

`pack_marker_supervision` joins labels to measured centroids and seven existing
3-D descriptors: linearity, planarity, scattering, roughness, return count and
vegetation/building return fractions. Those source fractions are context, not
labels. All 317 joins are exact. Missing descriptors keep explicit validity;
conflicting labels are withheld and overlapping area copies are deduplicated.

`Alton_User_Reviewed_Structure_Training.zip` is 10,729 bytes, with 225 support,
76 track and 16 queue labels. It includes the BNG/ODN source mapping and 98m
vertical offset for interpreting measured source-grid centroids. This is a
separate structural-supervision schema, not ground-material labels or a new
trained model. Every example stays in one marker-campaign/geographic group.
There are no reviewed foliage/building negatives or independent test areas;
no random-point split or park-wide accuracy claim is made. No model is trained
or promoted in this cycle.

## Candidate-discovery blind spot

Only three of the 317 measured annotations exactly intersect the earlier 4,788-row
candidate queue. This exposes a gap for the user-selected structures; it is not
an independent recall benchmark. Those three rows are resolved as support labels,
4,785 remain ignored, and the other 314 new labels are retained in the supervision
archive rather than discarded for lacking a prior candidate.

A bounded one-hop query around the 317 original measured seeds retrieves 431
additional source points within 2m for review. All retain ignored targets (255).
Neighbours cannot become seeds, proximity cannot assign semantics, and no
accumulated alignment or recursive label propagation occurs. Re-running short-gap
proposals using the reviewed measured anchors yields zero additional qualifying
connections after protecting existing source and user-annotation positions.
No broad completion is invented to increase the number of changes.

## Native feedback world

`Alton_Reviewed_Ride_Annotations.mcworld`: 10,957,495 bytes, SHA-256
`5aabf6573c624abb01d0d02bf100cbcbcec4963a89b4c9a359ba67ed1921ba53`.

All 152,029 records from the uploaded world remain byte-identical through the
export chain. The original markers, deletions, player records and source views
are preserved. Two additional 128m-square comparison tiles use the same source
crop X=592,Z=400, at one metre per block:

| View | Teleport | Interpretation |
|---|---|---|
| Original marked area | `/tp 2952 110 452` | The user's original edits |
| Measured labels | `/tp 52 110 50` | 317 class colours at observed return positions; no new geometry |
| All user annotations | `/tp 308 110 50` | Includes the 171 unmeasured annotations, separately from the first view |

Pink is support, red is track and cyan is queue line in the new tiles. These are
diagnostic semantic colours, not final building materials. All 42,546 original
measured crop positions survive in each tile. Unmarked source deletions remain
preserved in the original user view, but are not automatically interpreted as
negative labels in the new source-cloud comparisons.

Complete native audits verify 32,768 skin cells, 85,263 display point voxels,
34,816 heightmap columns including artificial markers and 108,144 non-air blocks.
Exact counts agree. Re-extraction, full database comparison and separate Amulet
reopening pass. The derivative is not Minecraft-client tested. Original user,
park and accepted-repair archives remain unchanged; no production repair or
whole-object label propagation is accepted.

## Validation and reproduction

The 90-test GIS suite passes with five optional native skips. The 17-test isolated
native suite passes with one optional GIS-neighbourhood skip (16 tests executed).
Regressions cover wrapped ZIP safety, exact axes, legacy wool state changes,
unused palettes/slabs, unmeasured additions, queue semantics, reference identity,
source grouping, overlap deduplication, conflict withholding and nonrecursive
review retrieval. The native fixture uses the real LevelDB/palette path with a
stub independent reader; all real 488 markers are independently checked with Amulet.

Run `python -m tools.extract_structure_markers` in the native runtime with the
marked ZIP, exact baseline, raw payload, explicit confirmed-meaning JSON and a
fresh output directory. Join emitted annotations with `pack_marker_supervision`,
retaining the source frame and whole campaign group. The final annotation bundle
also contains the unmarked-edit audit, resolved candidate queue, additional
unlabelled review points, source hashes and native-world verification receipts.
Machine-readable results are in `marked_world_supervision_2026-11-29.json`.

The subsequent [local track reconstruction trial](local_track_reconstruction_2026-11-29.md) actually trains these measured labels and exports separately marked predictions/short inferred fills. Its local diagnostic does not establish foliage rejection or production readiness.
