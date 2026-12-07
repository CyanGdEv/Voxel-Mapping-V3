# Exact user paving recipes

Saved user-specified weights without renormalisation: every recipe totals100%. Palette IDs retain screenshot numbering:1Red Brick,2Brown Brick,3Asphalt,4Stone. Machine-readable preset is alongside this document and `voxel_mapper.path_palette_recipes` supplies the same definition to rendering callers. These are block-appearance recipes, not physical material training labels.

Native block-name aliases: Bricks=`brick_block`; uncoloured Terracotta=`hardened_clay`; Grey=`gray`. All16 unique blocks checked against installed Bedrock translator specifications. Brown mushroom requires `huge_mushroom_bits=14` for cap texture on every face, verified by translation to universal face properties all true; default0 exposes pore texture instead. Any downstream native writer must preserve that state.

The deterministic texture sampler was tested on14,400 cells per palette: every material fraction within2 percentage points of requested weights; geometry remains unchanged. Four recipe/texture tests pass. Weathered asphalt decoration remains a separate contact-only treatment and may alter effective local percentages at stone boundaries; base recipe remains70/30.

No park world was repainted this cycle: numbered screenshots still need geographical registration. The existing legacy packed ground exporter has a limited16-block palette and rejects unsupported recipe entries; it must be expanded or a native shape-preserving texture writer used before applying this preset. Do not substitute different blocks silently. Preserve latest native roof slabs and stairs during that integration.
