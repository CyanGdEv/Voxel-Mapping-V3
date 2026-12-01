# Historical latest-label clean-RGB material pilot

Superseded as active training input by latest_clean_material_batch_2026-12-01.md.
The earlier limited pilot remains an archived experiment.

Work started by matching all17non-overview latest annotation views against44
existing JPEG images in the workspace. Earlier labels and model weights were
not imported.16views had no sufficient counterpart; Towers Street had a partial
geometric match to an untinted view of the same flowerbeds and paving.

The match uses52RANSAC inliers, median1.10resized-pixel reprojection error and
10.7% annotation-image span coverage. Its limited footprint is explicit. A
second geometric candidate was rejected for insufficient support.

## Colour verification and labels

The current annotation is compared to aligned original RGB under a local alpha-
blend model. Only eroded, low-residual overlap pixels are used. The measured
annotation opacity is approximately0.43for both brick and purple weathered-
asphalt fills, with median RGB blend residuals of1.55and1.50levels respectively.
Features are computed from the untinted original pixels, not inverse-composited
colours or annotation tint. Old red numerical marks, their margins, interface
extremes, image padding and unmatched regions are excluded.

Latest labels yield21,244candidate brick pixels and23,542candidate weathered-
asphalt pixels before sampling. Class3 is asphalt appearance with weathered
render variant5; no old class4labels were imported from the original screenshot.
Only current labels supervise this pairing.

## Trained artifact and deployment

A new120-tree provisional forest uses4,000training samples and2,000same-source
spatial holdout samples.32px tiles and an8px exclusion guard separate sampled
training and holdout regions. This internal check is not independent park-wide
validation, and the candidate labels do not prove physical material identity.

The pilot supports only brick and asphalt appearances. Brown-brick and stone
examples still lack clean paired training RGB. Active material policy records
the verified counterpart hashes and latest annotation provenance, but rejects
partial-class models at the shared world predictor. Earlier models remain
blocked. No OS-world registration has been established, and no world blocks
were changed.

Artifacts remain in the private evidence folder:
`/workspace/evidence/material-replacement-2026-12-01/street-clean-pilot`.
A clean-pair review image and training report are provided as downloadable review
files. Focused tests cover overlay exclusion, original RGB preservation,
singular transforms, partial-model deployment rejection and prior-policy gates.

Next: obtain/match clean counterparts for remaining latest annotations, add
independent-area validation, establish image-to-OS registration, and only then
create a texture-only Minecraft derivative with provenance and polygon fills.
