# Wicker Man captured versus missing 3D evidence

The user clarified that “error differential” means coverage gaps between captured geometry and missing ride sections, not classifier error. This audit starts from the immutable mapped circuit and reviewed measured-return records. One-metre horizontal route intervals are classified by evidence; no missing elevation or mesh volume is invented.

Across 779.259m of mapped horizontal route:

- 95m has reviewed 3D track-return support.
- 33m has unaccepted candidate support only.
- 202m has other usable, unclassified corridor returns.
- 301.259m has no usable returns under the search filters.
- 148m is mapped as covered, with unknown track heights.

These are horizontal support lengths, not measured 3D track completeness percentages. Crossings and adjacent branches can make horizontal projection ambiguous. True 3D shape error and missing volume remain unknown without a complete verified reference. Reviewed support uses 282 eligible original returns; four other reviewed returns fail the horizontal/covered search gates and are preserved in source data.

A fresh scan of the original 10,537,336-point LAS widened the search to 5m around missing uncovered sections. It retrieved 88 additional source returns absent from the prior corridor extraction, with original point indices and ODN heights. They remain unclassified review evidence and can be supports, nearby structures or residual vegetation. Ground, classified vegetation/noise, covered segments and heights outside 0.75–40m above terrain are withheld. No model labels, gap points or world blocks were created.

Outputs include coverage CSV, 2D interval GeoJSON, new measured-return NPZ, hash-bound report, and 2D/3D review map. All 88 coordinates were independently read back against original LAS point indices. Interval lengths partition the full route. Focused projection tests verify endpoint clamping and degenerate segments. Downloadable ZIP includes provenance and OpenStreetMap attribution.
