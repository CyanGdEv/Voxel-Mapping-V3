# Experimental facade material learning (phase 6)

Seven-class Random Forest: brick, sandstone, stone, timber, plaster, concrete and glass. Six input channels are the phase-4 rectified RGB median and standard deviation. Building-disjoint holdouts and capture-disjointness are required; all classes must occur on both sides. Confidence and top-two margin gates produce unknown cells instead of forced labels. Reports include held-out coverage, accuracy among accepted predictions and class recall including abstention.

Run:
```
python -m tools.classify_facade_materials --imagery facade-review --training material-samples.json --output material-candidates.json
```
Training JSON contains features, labels (strings), building_ids, capture_groups and held_out_buildings. Use real reviewed samples from separately located buildings, not synthetic labels or duplicates. The target building and capture groups must be absent from the entire training/evaluation corpus.

The tool consumes the existing phase-4 faces.json, report.json and hash-checked NPZ payloads. Only confidently classified semantic background cells with at least two capture groups are eligible. Generates deterministic per-cell review proposals for existing facade coordinates; never edits a world. Palette choices are appearance proxies. No roof material inference from wall imagery. Native application needs a further review-bound wall ownership/geometry gate; until that exists these are evidence candidates, not placement instructions. Synthetic tests demonstrate only classifier mechanics and validation. No real-world training data or live imagery supplied. Mapillary pilot secret is absent in prior CI.
