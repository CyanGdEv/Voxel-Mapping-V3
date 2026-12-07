# Reviewed facade material placement

This stage applies only explicit approved candidate IDs to a derivative of an inferred surveyed shell. The exact original area layer is required and its hash must match park.json. Ownership is rasterized from original footprints and boundaries; overlapping ownership, unaccepted shells, tagged heritage and shelter features are excluded. Source-tagged wall materials, existing window/door edits, roofs, boundary blocks and occupied non-placeholder cells are protected. Conflicting observations are withheld even if only one was approved. No change to voxel occupancy. The composer checks the exact prior block and retains native full-volume readback.

Run:
```
python -m tools.apply_facade_materials --baseline packed --areas original/areas.geojson --proposals material-candidates.json --review approved.json --packed styled-review
```
The review JSON must contain baseline_payload_sha256, proposals_sha256 and approved_candidate_ids. Optional --output, --work and --template-native export the native world. This is review-gated, not autonomous promotion of classifier output. If openings have already been applied, proposals must be regenerated or reviewed against that exact derivative identity. Historic features lacking tags can still require manual review. Real material accuracy, image availability and park client appearance remain unverified.
