# Replace previous material-training sources

The user superseded all earlier material training with the latest five uploads:
car-park ZIP, nine-path ZIP, additional-path ZIP, Towers Street weathered-asphalt
image and overview image.18 image files are registered by hash in
`configs/material_training_policy.json`. Earlier artifacts remain archived but
are excluded from active material training/inference, including the earlier
semantic dataset when used through the combined material pipeline.

## Per-image labels

- Most purple regions are unknown and cannot train material labels. Purple in
  the Towers Street upload explicitly means weathered asphalt.
- Blue indicates asphalt access roads in car-park annotations and possible
  stone/slab paving in certain path annotations. No global colour-to-label map.
- Cyan generally denotes weathered-asphalt candidates; red denotes brick
  candidates, with tan-brick wording in the second additional image.
- Yellow is gravel/compacted aggregate candidate, not a forced stone or brown
  brick label. The overview is a duplicate reference, not another training sample.
- Weathered asphalt maps to asphalt appearance plus render variant5, preserving
  the established four material groups and separate weathering rendering.

## Enforced state

`material_training_policy` guards the trainer, shared screenshot predictor and
combined OS material resolver. A model must prove active batch ID, approved
clean-image hashes and exclusion of annotation overlays. Historical models lack
this provenance and are rejected before prediction. Existing generated worlds,
OS geometry and geometry/elevation reconstruction are unchanged.

All supplied images have coloured annotations baked into their pixels, without
separate clean RGB originals and polygon masks. A subsequent matching step found
an untinted Towers Street counterpart in existing workspace imagery. Its old
numerical marks are masked, and only the latest Towers Street brick/weathered-
asphalt labels supervise the clean RGB samples. That initial overlap is now archived. The completed untinted upload supplied
ten verified clean pairs for the new experimental model; stone views and OS
registration remain unresolved. See latest_clean_material_batch_2026-12-01.md. Earlier material and semantic colour models
are not fallback models. See matched_material_pilot_2026-12-01.md for the new
partial training result and remaining coverage/registration requirements.

15 related tests pass, including source-allowlist enforcement, rejection of old
models at the shared predictor, overlay-only rejection, preservation of polygon
holes and the weathered-asphalt rendering rule. Unit classifier mechanics use
an isolated no-policy synthetic fixture; the actual replacement policy remains
enforced for normal training/inference.
