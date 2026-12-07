# Reusable path material patterns

Four Bedrock rendering categories are defined in `ground_surface.PATH_PATTERNS`.
They are independent of material classification and geometry/elevation evidence.

| Material | Pattern |
|---|---|
| Brick | 85% brick blocks, 10% granite, 5% polished granite |
| Asphalt | 85% gray concrete, 10% gray terracotta, 5% stone |
| Stone | 60% stone, 25% andesite, 15% polished andesite |
| Boardwalk | Oak planks, with regular spruce accent strips every eight blocks |

Percentages are appearance weights, not material probabilities or guaranteed
counts in every small patch. Boardwalk uses a directional repeating pattern,
not stochastic species assignment; its species/strip spacing is a design
choice, not surveyed construction evidence. Direction can be X or Z. Exact
curving board layouts and decorative paving designs require additional evidence.

`path_pattern_block(material, world_x, world_z, seed=0, direction='x')` selects a
block deterministically from absolute metre/block coordinates, including negative
coordinates. Chunk partitioning, worker order and generation order do not change
the texture. Existing aliases `brick_paving`, `stone_paving` and `wood` map onto
these styles. Unknown material retains its original semantic label and uses a
clearly flagged stone fallback. No imagery labels/model class IDs are changed.

This commit defines and tests the reusable rendering styles; it does not assign
new materials to park polygons, replace the previous world, or claim a textured
world export. Before using styles in a world, retain material evidence/confidence,
apply palettes only within the aligned surface masks, validate native Bedrock
block translation and verify the resulting native geometry. Reviewed material
boundaries should override generic/unknown styles without changing path widths.

Three tests cover order/chunk independence, negative coordinates, directional
boardwalk strips and unknown labels remaining unknown.
