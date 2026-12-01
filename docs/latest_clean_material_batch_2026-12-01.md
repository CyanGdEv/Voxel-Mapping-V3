# Material retraining from the completed untinted upload

Thirty newly supplied untinted images were retained privately and matched to the
latest active annotations. Ten pairs passed geometric and photometric screening:
four car-park views, three Gardens path views and three additional paving views.
No earlier material labels or model weights were reused.

The pairs have 138–999 feature inliers. Their annotation blend residual medians
are below one RGB level, with opacities around 0.204 for the car-park set and
0.255 for the path/additional set. Colours are learned from the aligned untinted
pixels, not recovered from overlay tint. Both source and annotation hashes are
checked, and the per-image legends retain their distinct meanings.

## Current model

A new 160-tree forest is trained on 28,000 samples:

| Appearance | Samples |
|---|---:|
| Brick candidate | 2,000 |
| Tan/brown brick candidate | 2,000 |
| Asphalt | 12,000 |
| Gravel/compacted aggregate candidate | 12,000 |

Unknown annotations supply no training samples. Pastel purple unknown swatches
are detected separately from the saturated weathered-asphalt annotation used
for Towers Street. Cars, vegetation, interface extremes, strong shadows and
texture edges are screened heuristically; complete object removal is not proven.
Candidate brick/aggregate labels remain weak appearance evidence.

Gravel is not mapped to stone or brown brick. The shared predictor records its
candidate class separately and abstains from the original four-group renderer.
The approved paving recipes and weathered-asphalt transition rule remain intact.

## Validation and deployment limits

Overlapping views of parking, Gardens and Mutiny areas share site groups. The
reported split trains on parking and holds out Gardens/Mutiny. Brick classes are
absent from that training partition, so this split cannot independently validate
them; no park-wide accuracy is claimed. The final experimental forest fits all
available samples after recording that limited holdout result.

There is still no matched clean source for the stone-labelled views. Consequently
the world predictor rejects the incomplete material model. Image-to-OS world
registration also remains unestablished. No geometry or Minecraft blocks changed.
The former Towers Street-only clean counterpart is archived rather than an
active RGB training input for this new experiment. All active RGB hashes now
belong to the ten validated sources from the completed new upload.

21 focused tests pass, including pastel-swatch handling, exclusion masks, unknown
candidate abstention, old-model rejection, class-coverage gates, polygon holes
and recipe preservation. Source images, masks, weights and detailed reports stay
in the private `material-replacement-2026-12-01/new-clean-batch` evidence folder.
The sample review and report are available as user downloads.
