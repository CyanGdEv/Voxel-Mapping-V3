# Evidence-aware environment detail (phase 1)

Opt-in derivative of the surveyed park generator. Uses tagged OSM point features, not a fabricated distribution of props. Supports generic benches, picnic tables, lamps, bollards and bins. Anchor locations are mapped; shape, orientation and dimensions are procedural proxies. Features on a path, water, building, uneven terrain, outside the grid or colliding with any existing block are withheld as entire objects. No edits to the input payload. The report includes each candidate's source tags and rejection reason. Furniture explicitly mapped within a path is conservatively withheld, even if it exists in reality.

Run from repository root:
```
python -m tools.add_environment_details --allow-inferred-preview --baseline packed --osm-xml park.osm --packed packed-details
python -m tools.add_environment_details --allow-inferred-preview --baseline packed --osm-xml park.osm --packed packed-details-native --output detailed.mcworld --work native-work --template-native native-template
python -m unittest discover -s tests -p test_environment_details.py -v
```

The native export uses the existing full-volume and heightmap readback. This phase is not an AI retraining, not a complete Arnis replacement and not a validated field-accuracy claim. Client rendering, furniture shape fidelity, actual coverage and real park throughput remain to be checked. Future work: mapped fountains, regional and thematic facades, explicit off-path hardstanding placement with navigation clearance, detailed structures, measured geometry first and seeded procedural fallbacks only in designated layers.

Accuracy policy update: generic furniture is preview-only and requires explicit --allow-inferred-preview. See geometry_accuracy_policy.md.
