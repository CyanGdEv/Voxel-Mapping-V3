# Approximate retaining walls with user-selected texture

Applied user-confirmed weights: stone32%, stone bricks10%, cracked stone bricks11%, mossy stone bricks10%, andesite16%, cobblestone21%. Coordinate hashing makes the pattern repeatable across chunks and workers. Weights are distribution targets, not exact counts in every wall.

Used surveyed obstructing-boundary lines with a bounded 1–6m DTM difference across 2m perpendicular samples on each side. These are approximate retaining-wall candidates, not verified masonry classification: ordinary slopes can pass this heuristic. 4,259 candidate columns; withheld 2,482 columns without a bounded step, 2,221 on paths/water and 83 near bridge clearance. Two-block fallback is restricted to explicit retaining-wall descriptions and was not applied blindly to generic boundaries.

Export placed 8,345 blocks across 356 source features, replacing only diagnostic light-grey markers or air. 3,331 occupied block positions retained. Exact distribution: stone2644, andesite1342, cobblestone1731, stone bricks844, mossy818, cracked966. Existing terrain and other non-marker geometry were not excavated or replaced. Heights vary with terrain cross sections. The palette represents the requested appearance, not measured real materials.

All 8,345 placed blocks independently reopened and matched. Affected heightmaps rebuilt. Connected bridge rechecked with two blocks of headroom and its 97-cell route preserved. Seven palette/height/structure/connection regressions passed. Original baseline archive unchanged; Minecraft-client testing remains outstanding.

Deliverable: `/workspace/shared/downloads/os-structures/Alton_Gardens_Retaining_Walls.mcworld`. Adjacent JSON contains every block substitution, TOID, height basis, output hash and limitations. Private GIS plan: `/workspace/evidence/gardens-os-premium-2026-11-29/retaining-wall-plan.json`. Existing OS coverage is the Gardens envelope, not the entire park. Native export uses existing archive/Amulet utilities; unrelated surface-mesh work remains untouched.
