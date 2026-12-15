# Canopy-driven geometry pilot

Opt-in, review-only module based on integrate/all-features (PR #190).
No production world or accepted geometry is modified.

Run:
```sh
python -m voxel_mapper.canopy_geometry_pilot input.json review.json
python -m unittest discover -s tests -p 'test_canopy_geometry_pilot.py' -v
```

Input example (synthetic, not a surveyed tree):
```json
{"frame":"local_minecraft_xyz_1m","source_id":"synthetic",
 "protected":[[2,4,0]],"trees":[{"id":"a","root":[0,1,0],
 "foliage":[[0,3,0],[1,3,0],[0,4,0],[1,4,0]]}]}
```

Coordinates must already be registered in the same local x-east/y-up/z-south
(or consistently supplied local z-axis) one-metre frame. Root is the first
free above-ground cell, supplied by the caller, not surveyed by the pilot.
Clearance cells must be supplied, including the full train envelope.

Measured foliage remains intact as an evidence layer; rendered leaf cells
exclude protected cells and cells occupied by procedural wood, both recorded
separately. Candidate branches connect by six-neighbour paths through a
one-cell crown halo and bounded trunk corridor. Farthest-point crown
attractors select branches; small trees use fences, larger trees use logs
below the crown and fences above. Unreachable lobes are reported, not
connected by arbitrary long beams. Crown overlap is rejected for review;
neighbouring crowns are protected. Tree order is stable by ID.

Next: classify raw point returns using independent geometry and route evidence;
retain unknowns and source class disagreement; segment individual crowns;
estimate roots using terrain and observed trunk evidence; derive protected
ride/building/bridge envelopes; adapt to the native world exporter. Validate
first on Vampire, then Dragon's Fury and Tiger Rock. Compare per-class
precision/recall, crown ownership, clearance and actual export readback.
This pilot has no trained classifier, point-cloud ingestion, native world
placement, production integration or measured accuracy claim. It operates at
one-metre resolution, not continuous botanical branch geometry.
