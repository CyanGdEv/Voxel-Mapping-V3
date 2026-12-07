# Rescan with eight user-confirmed brick samples

The user confirmed original review cards2,3,4,10,11,12,15and16as brick. All eight
source point identities and extracted feature vectors are hash-bound in the
review ledger. The initial five-point review stays archived and is superseded
by the cumulative eight-point manifest.

The experimental model was retrained from the canonical28,000active samples
plus exactly eight reviewed point samples:28,008rows total. No patch/polygon
neighbours or unreviewed predictions become labels. All rows have equal sample
weight; the normal classifier class balancing remains unchanged. Canonical
retraining prevents double-counting the earlier five-point subset.

## General rescan

- 279registered aerial RGB views,28,450source observations and14,229deduplicated
  OS paving review cells.
- Model suggestions:342brick,1,072tan/brown brick,1,310asphalt,4,287gravel,
  and7,218uncertain cells. Seven cells have conflicting-view proposals.
- Excluding reviewed points, two cells newly cross the brick proposal threshold
  and seven prior brick proposals are withdrawn.524proposal cells change class.
- Five newly reviewed corrections remain uncertain to the model despite their
  accepted human labels. Human labels stay authoritative; no score is fabricated.

## Brick appearance search

A separate, explicitly review-only nearest-appearance search uses the eight
reviewed feature vectors. Distances use the same five Lab/texture dimensions,
scaled by the training interquartile ranges; the fixed radius is0.35.

It finds nine similar unreviewed cells and selects eight spatially distinct
cards. Reviewed seed points are excluded within8m, earlier card points within4m,
and new cards are spaced by at least8m. This reduces immediate spatial repeats,
not shared acquisition/geographic lineage. Colour/texture similarity does not
prove brick material. New accepted labels remain zero.

The new sheet is explicitly ROUND2, numbered1–8, with cyan circles at the exact
sample pixels. The package includes the eight source confirmations, new card
identities, general scan queue and before/after counts. Original card references
are not overwritten. No Minecraft blocks or OS geometry changed.

27related tests pass, including human-review hash/coordinate checks, stale-model
and partial-world-deployment guards, spatial novelty, candidate conflicts,
polygon boundaries and palette invariants. Stone training coverage and absolute
imagery/date uncertainty remain unresolved. This is not independent accuracy
validation or a completed park-wide material map.
