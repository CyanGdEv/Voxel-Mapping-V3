# More material-review data from Alton aerial imagery

The latest clean-image material model was used only to propose review samples,
restricted to the unchanged OS paving polygons. No earlier training labels were
read from the aerial archive, and no model predictions were fed back as truth.

## Sampling result

- 279 registered RGB views sampled from the existing aerial archive.
- 19 unregistered views withheld; other views lacked eligible clean paving.
- 28,450 source observations, deduplicated to 14,229 OS paving cells.
- 6,905 material suggestions: 347 brick, 1,061 tan/brown brick, 1,343 asphalt,
  and 4,154 gravel candidates.
- 7,324 uncertain cells, including eight conflicting-view cells.
- A balanced/spatially spread queue of 2,747 entries, plus numbered example
  cards with source coordinates and an editable review JSON/CSV.

The sampler erodes OS polygons by 0.35m for sample selection only, excludes mapped
buildings/water, and filters foliage, extreme brightness and high-variance
objects heuristically. It retains at most one representative per metre cell per
view. Rotated image bounds use all four corners. Disagreement stays uncertain;
a supported observation supplies the representative record instead of a higher-
score outlier from another view.

Scores are uncalibrated. Proposals require a minimum score, class margin and
nearest-training-feature support, but these checks cannot prove material type.
Stone is still missing from model training and remains a possible alternative
to the proposed classes. Training/inference scenes can overlap or share imagery
lineage; this result is not independent validation or park-wide coverage.

## Safety of the learning workflow

The source policy now distinguishes explicit review-only inference from world
inference. Review can run the current partial-class model, but still requires
latest-batch image/annotation provenance and overlay exclusion. World inference
continues to require full material coverage and rejects the partial model.

Every sample is marked as a proposal with `accepted_training_label=false`.
Review fields start blank. New accepted training labels: zero. World blocks
changed: zero. OS geometry changed: false. The model and OS source hashes remain
unchanged. Old archive label-mask members were not read, only manifest and RGB.

23 related tests pass. Tests cover conflict handling, representative provenance,
review/world policy separation, colour screening, earlier-label exclusion and
polygon/recipe invariants. The downloadable review package contains the queue,
numbered cards, candidate coverage, source report and review instructions.
