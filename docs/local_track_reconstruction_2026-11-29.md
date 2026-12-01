# Local reviewed-track learning and native reconstruction trial — 2026-11-29

**Heightmap correction:** The subsequent [park-wide surface repair](park_building_surface_repair_2026-11-29.md) found that these previews used absolute heights where Minecraft-saved v9 chunks require heights relative to minimum Y=-64. Earlier height checks repeated that incorrect assumption. Source/block counts and training results remain unchanged; use the corrected derivative for client-compatible heightmaps.

Actually trained a local 3-D track classifier on the uploaded world annotations,
ran nearby inference and exported a native Bedrock comparison world. This is an
experimental derivative, not a promoted model or an accepted repair of the park.
The existing 2-D ground-material model cannot represent these structural targets;
it was not replaced. No additional datasets were needed for this trial.

## Training and diagnostics

- 76 measured track positives; 225 reviewed supports and 16 queue voxels as
  non-track examples. No reviewed foliage/building negatives exist. The 171
  unmeasured annotations, including 14 track additions, are displayed but never
  trained as measured returns. Unmarked points/deletions remain unlabelled.
- Reuse the cached measured voxel centroids and source counts. Compute 23 physical
  features: height above the registered DTM, log return count, and shape,
  roughness, principal-axis/normal orientation and count at 1.75/3/5m radii.
  Up to 32 measured neighbours; fewer than four yields missing shape values.
  Provider LiDAR semantic classes are not training targets or automatic negatives.
- Compare shape-only against shape plus four local-curve residual/extension
  features. ExtraTrees: 128 trees, depth 7, minimum leaf 2, balanced classes,
  seeds 41/42/43. Median imputation and missing indicators fit on training only.
- Three longitudinal holdouts, each containing 25–26 reviewed track voxels,
  with a **3m horizontal** buffer excluding training samples near held-out points.
  The contextual curve is fitted only to training positives in each fold.
  Entire-object labels help define the holdout axis/strata, not the fitted curve.
  Neighbourhood shape uses the unlabelled measured scene, including an 8m halo.
  This is a transductive local diagnostic on one selected object, not independent
  geographic validation, park-wide accuracy or cross-park evidence.
- Operating threshold 0.8 is fixed, not optimized on this holdout.

At that threshold (track versus reviewed supports/queue only):

| Model | Seed | Precision | Recall | F1 | TN / FP / FN / TP |
|---|---:|---:|---:|---:|---|
| Shape | 41 | 82.35% | 18.42% | 30.11% | 238 / 3 / 62 / 14 |
| Shape | 42 | 88.24% | 19.74% | 32.26% | 239 / 2 / 61 / 15 |
| Shape | 43 | 83.33% | 19.74% | 31.91% | 238 / 3 / 61 / 15 |
| Shape + curve | 41 | 88.89% | 31.58% | 46.60% | 238 / 3 / 52 / 24 |
| Shape + curve | 42 | 87.50% | 27.63% | 42.00% | 238 / 3 / 55 / 21 |
| Shape + curve | 43 | 85.71% | 23.68% | 37.11% | 238 / 3 / 58 / 18 |

Mean precision/recall/F1: shape 84.64/19.30/31.43%; shape + curve
87.37/27.63/41.91%. Mean average precision is 77.21% versus 76.27%, so
context does not improve every metric. Low recall and absent foliage negatives
prevent promotion or claims that foliage confusion is solved. All raw fold
indices, confusion matrices, source hashes and limitations are in the JSON.

## Actual reconstruction changes

Inference covers a 128m square, source-grid X/Z origin (592,400), EPSG:27700.
It requires all three classifiers to score at least 0.8, a 1.5m curve tube,
at most 6m longitudinal extension, and at most 8m from an original reviewed
track centroid. The curve/seeds stay fixed; detections cannot extend themselves.
Known reviewed non-track points and protected ruin returns are excluded.

- **21 additional observed voxels** are candidate track. All are within the
  existing marked section; no reliable longer continuation was found.
- **37 previously empty voxel positions** are filled by inferred short brackets.
  Endpoints are original observed track/reviewed-or-predicted positions, never
  newly filled positions. Every bracket is at most 2.45m (limit 2.5m).
  Existing measured positions, all manual additions and reviewed supports/queue
  cannot be overwritten. New positions are not added back to training.
- Confirmed measured track was already one 26-neighbour component; it remains
  one component. The result reduces local voxel gaps, not disconnected route
  count, and does not prove the inferred thickness matches the physical track.
- The full-scene comparison changes 21 display colours and adds 37 blocks beyond
  the user-annotation copy. The filtered view displays 148 track voxels: 76
  measured confirmations + 14 user additions + 21 predictions + 37 inferred fills.
  It retains reviewed supports/queue but hides unclassified points for inspection
  only. Original/raw and full-scene points remain intact elsewhere in the world.
- No building walls, ruins, openings, complete ride layout or material palette
  are repaired by this track-specific experiment.

## World and checks

`Alton_Track_Reconstruction_Trial.mcworld`: **10,986,064 bytes**.
SHA-256: `b9bcc563229beeddbe56b73d116239864a7116ef3f195ee8fe6f46ec208ffc99`.

All **152,029** uploaded-world database records are preserved byte-for-byte.
Adds 926 records in 204 chunks (three 128m comparison views plus direction
markers). The original uploaded ZIP, normalized input copy, accepted repair
world and production repair gates are unchanged.

Complete checks in the final re-extracted archive verify 49,152 terrain skin
cells, 86,017 display points, 52,224 native heightmap entries and exactly 126,304
new non-air blocks. Independent Amulet reopen samples also pass. Source-point
counts are display checks, not independent observations or accuracy votes.
Minecraft client import/render/play/save has **not** been tested.

| View | Teleport near marked track |
|---|---|
| Your annotations, full source scene | `/tp 56 110 52` |
| Full scene plus predictions and short fills | `/tp 312 110 52` |
| Filtered reconstructed track/supports/queue | `/tp 568 110 52` |
| Preserved original marked scene | `/tp 2952 110 452` |

Red = confirmed track (includes separately recorded user additions), pink =
confirmed support, cyan = confirmed queue, yellow = unreviewed model track,
white = inferred gap fills. These are diagnostic colours, not construction
materials. Player records remain intact and may retain the original position;
teleport explicitly to compare views.

## Reproduction

Python 3.12.14 / NumPy 2.3.5 / SciPy 1.17.0 / scikit-learn 1.8.0 for the actual
training trial; use `pip install '.[gis,structure-train]'`. Run the existing
marker extraction first to obtain the measured supervision archive and annotation
JSONL. Input identities are recorded in the accompanying JSON; binaries remain
outside Git. Model weights and all prediction positions are persisted locally.

```sh
python -m tools.train_local_track --training "$TRAINING" --context "$CONTEXT" --dtm "$DTM" --annotations "$ANNOTATIONS" --output "$TRIAL"
python -m tools.prepare_track_preview --raw "$RAW_PACKED" --trial "$TRIAL" --annotations "$ANNOTATIONS" --output "$PREVIEW"
```

`--origin-xz` and `--crop-xzwh` configure the source-context origin and crop;
defaults select this Alton trial. Grid/datum registration comes from the reviewed
archive. The fitting/classification algorithm contains no ride-specific layout.
Use the isolated pinned NumPy 1.26/Amulet Bedrock runtime for:

```sh
python -m tools.export_track_comparison --preview "$PREVIEW" --baseline "$NORMALIZED_USER_WORLD" --output "$WORLD" --work "$FRESH_WORK" --report "$NATIVE_REPORT"
```

The wrapper reuses the existing exporter/verifier for all three views. Model
previews require explicit opt-in, unaccepted/non-production metadata and verified
model/prediction hashes; models are not deserialized in the native runtime.
Default source-atlas and production repair behavior remains guarded.

Validation: 97-test suite passes (five optional native skips); seven targeted
structural tests all execute/pass. Isolated native suite: 24 total, 17 execute
and seven optional GIS/learning skips. Tests cover horizontal leakage buffers,
train-only curves, missing shape descriptors/orientation, original-anchor reach,
protected/occupied voxels, bounded non-recursive brackets, deterministic learning
and experimental artifact identity checks.

Next useful supervision is reviewed track beyond both endpoints plus examples
of foliage/buildings that resemble track. Larger gaps need independent aligned
geometry; this local learner cannot establish them from absent returns.
