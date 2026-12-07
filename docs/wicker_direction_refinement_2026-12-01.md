# Wicker Man direction refinement

A ride-local experiment uses the existing 15,404 original corridor returns and preserved source-point IDs. Only the 286 reviewed track returns and 576 reviewed nontrack returns provide labels. Old candidates and unclassified points are never training labels.

Features combine local 2.5m PCA shape, principal-axis verticality, mapped-route tangent alignment/distance and height above the DTM. Four geographic 10m-block folds with a 3m training exclusion buffer compare shape-only and route-direction models at a fixed 0.85 uncalibrated threshold. Direction changes give only small local gains: track recall remains roughly 0–24%, and one fold retrieves no track. This is not accepted as an improved production extractor.

The final review-only fit retrieves 58 potential returns; local 3D adjacency reduces these to 45, of which two overlap previous candidates and 43 are newly retrieved. These are original measured points, not interpolated geometry. Fifty-six 10m route intervals contain no reviewed/refined evidence, a retrieval gap measure rather than a completeness assessment.

The downloadable ZIP contains the candidate payload with immutable source ordinals, full report, missing-section intervals and a review image. Readback verifies finite coordinates, unique source IDs, unreviewed-only candidates, distance gates and no invented points. Synthetic tests distinguish sloped track-like lines from vertical supports and verify descriptor extraction preserves coordinates. No world changes or complete track/support/theming model is claimed.

Next evidence need: reviewed track and explicit confusing supports/vegetation/building negatives in additional separated sections. Local candidate connectivity does not establish track identity or resolve stacked track, banking or tunnels.
