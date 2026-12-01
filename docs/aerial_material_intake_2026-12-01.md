# Aerial material training and polygon completion

Both uploaded ZIPs were inspected and retained privately outside Git. No supplied
Python scripts were executed. The semantic dataset contains one clean964×1536
image with approximate image-coordinate masks: water, grass, canopy, hardscape,
roof, road/parking and ride feature. These IDs are NOT the paving appearance IDs.
There is no georeferencing or exact material ground truth in that dataset.

The additional ZIP contains three annotated, colour-tinted images. Their legends
say possible brick/weathered asphalt, likely gravel and unresolved material.
They are weak annotation references; training colour from their tinted pixels
would teach the overlay colours. No new material colour samples were taken from
them. Clean untinted source images are needed to use those regions for colour
training. Gravel is not silently relabelled as stone or brown brick.

## Completed work

- Trained a provisional semantic screening forest on28,000clean-image samples,
  using eroded semantic mask interiors.10,500same-image spatial holdout samples
  use128px tiles with an8px training exclusion guard. This is an internal check,
  not independent park accuracy. Model/report remain private in
  `/workspace/evidence/material-intake-2026-12-01/semantic-model`.
- The existing four-material appearance classifier remains separate and can now
  exclude semantic non-paving/uncertain pixels before material inference.
- `complete_polygon_palette` fills uncertain visible or occluded cells from the
  closest supported material by four-neighbour path distance inside the SAME OS
  polygon. It cannot jump through holes, disconnected components or boundaries.
- An entirely unsupported component can use original evidence in explicitly
  connected polygons. A nearby supported endpoint is required; the component
  then receives a coherent inferred group. This never recursively uses inferred
  cells as fresh evidence. Source distance and provenance are retained.
- Stone/asphalt contact gets render group5, weathered asphalt. Entirely hidden
  components supported by opposing stone and asphalt also get group5.
  The default renderer uses70% approved asphalt recipe and30% approved stone
  recipe. It is a provisional style weight, not observed material composition.
- `resolve_os_image_materials.resolve` combines semantic screening, the existing
  material classifier, completion and exact approved Minecraft palettes. Inputs
  must already share a verified geospatial grid. OS geometry/elevations and
  training labels remain unchanged. No image-to-world registration is invented.

Eight focused existing/new tests pass, covering polygon holes, excluded
neighbours, occluded support, mixed connected inference, weathered rendering and
preservation of the four original recipes. No world was repainted from these
unregistered uploads, and no new four-material classifier was trained on their
semantic IDs or tinted overlays.
