# OS structure/step preview

Materials work paused. Reused the partial cached Gardens MasterMap Area/Line evidence and full-park ground-only baseline. Ground materials were not reclassified. Exported a separate native world with 41 building-outline features, 145 obstructing-boundary features, 167 contributing step features (overlapping line/area evidence, not 167 independent staircases), and three fountain outlines.

Legend: white wool building outlines; light grey wool obstructing boundaries (not verified masonry walls); cyan wool fountain outlines; orange wool mapped steps with unresolved direction; stone stair blocks where the local 1m DTM supports an uphill direction. One-block outlines are diagnostic markings, not measured wall heights or building volumes. Bridge/archway/overhead outlines are not draped onto the ground.

Initial export: 2,695 white, 2,699 light grey, 39 cyan, 414 orange and 216 stone stair blocks. All 6,063 independently reopened through Amulet and matched. Baseline archive hash unchanged. Seven survey/classification regression tests passed. Provider positioning and individual stair riser accuracy remain unvalidated. Minecraft client testing outstanding.

## Bridge height inspection

Examined three bridge polygons against the 2022 EA DSM/DTM. Two footbridges were withheld: first has DSM p10–p90 of 181.17–184.31m ODN (ambiguous variable returns); second has only ~0.84m median separation above DTM, insufficient to establish a deck.

TOID osgb5000005122072903 has 34 interior DSM cells, p10/median/p90 176.819/176.919/176.982m ODN. Median terrain is 172.180m ODN. A blue-wool deck candidate is placed only inside those source polygon cells at block Y78 (top79), using the existing 98m vertical offset. This is an inferred flat surface candidate, not independently verified bridge-return classification. No supports, rails or shape beyond the source footprint are invented.

Private plan: `/workspace/evidence/gardens-os-premium-2026-11-29/structure-placement-plan.json`, bound to the packed terrain hash; bridge audit is alongside it. Export via `tools.export_os_structure_preview` consumes the plan, uses the existing archive utilities/Amulet codec and verifies exported changed blocks. GIS preparation uses `prepare(sources,packed)`; the bridge candidate is an explicitly reviewed addition to the plan. Cached area/line paging is incomplete, so this is not complete park coverage. Premium geometry remains outside Git.

Deliverable: `/workspace/shared/downloads/os-structures/Alton_OS_Structures_Bridge_Preview.mcworld`. Change receipt uses the same basename with `.json`. The original baseline remains unchanged. The derivative includes the full prior ground preview and bounded OS additions, not complete reconstructed buildings/walls.

Final bridge-inclusive export: 6,097 blocks independently checked, including 34 blue wool deck candidates; 1,820,917 bytes. SHA256 d69f7bc9d89f8b5463a8ebd3b41106d47cacdf43be331e0b2014bad8977a358f.
