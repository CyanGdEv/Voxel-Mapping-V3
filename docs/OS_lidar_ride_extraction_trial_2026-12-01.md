# OS, mapped rides and LiDAR extraction trial

The user requested ride/coaster markings paired with LiDAR and aerial imagery for geometry extraction. The cached premium OS Topography layers contain 2,547 areas, 7,090 lines and 102 points. None explicitly identifies a coaster or amusement ride. Generic OS features, building outlines and overhead structures can provide footprint context, but cannot be promoted to track semantics.

The first park-wide trial pairs 85 OpenStreetMap track ways with nearby OS linework and structure footprints. OSM is named separately from OS. It scans 10,537,336 original 2022 LiDAR returns and retrieves 8,647 non-vegetation elevated candidates within 2.5m of uncovered mapped routes, more than 1.5m above the DTM. Thirteen covered/tunnel ways receive no overhead height inference. One-metre aerial RGB is sampled as context only; older material annotations are not read.

Outputs in the private evidence folder are mapped routes, generic OS context, measured candidate coordinates with source classes/chainage/terrain height/RGB, and a hash-bound report. The downloadable candidate ZIP contains measured returns, the report and a 2D/3D diagnostic image; it omits raw OS geometry. Readback verifies finite coordinates, corridor distance, terrain separation, excluded classes and absence of covered-way candidates.

These returns are not confirmed track: supports, buildings and residual vegetation can remain. Vertical crossings, banking and track width are unresolved. Nearby footprint context is not a recovered 3D theming model. Thin/hidden/underground geometry is missing. The 2022 survey predates Nemesis Reborn; historic and current layouts must not be conflated. No complete mesh or world modifications were produced.
