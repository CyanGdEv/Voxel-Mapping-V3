# Full cached-park OS feature integration — 30 November 2026

Acquired all three advertised MasterMap topography geometry layers over the existing2048×1088m grid using eight bounded tiles and two acquisition workers.126 actual API requests. Every tile completed its page sequence within the30-page/layer cap. Merged shared TOIDs once; conflicting geometry/attribute revisions fail rather than silently combine. Final unique inventory:2,547areas,7,090lines,102points=9,739features. Cache envelope identity is checked before reuse. Private source data remains outside Git.

## Actual feature evidence

543building features have populated OS roof-base/max-height attributes;781areas have a minimum height. [OS BHA definitions](https://docs.os.uk/os-downloads/products/buildings-and-infrastructure-portfolio/os-mastermap-topography-layer-building-height-attribute/os-mastermap-topography-layer-building-height-attribute-technical-specification/feature-type/building-height-attribute) establish AbsH2 as roof-base/eaves height and AbsHMax as highest point, potentially including rooftop structures. They are not interchangeable flat-roof heights. Source BHA confidence/process date retained. DSM roof samples must lie within these plausible height bounds or retain existing class6-anchor support. No claim of independent lineage/calibrated confidence.

Building plan:540supported shell candidates,253insufficient roof support,11heritage/archway/invalid cases protected.529building features receive actual new edits. Source roof/polygon geometry retains courtyard holes; local gap interpolation and vertical seams use the existing bounded building reconstruction. Grey wool walls and white wool roofs/native current white wool slabs retained. Inferred façades are not measured architectural details or interiors.

Complete inventory also includes step extents, roadside/vegetation context, water polygons/lines, banks/cliffs, untyped obstructing boundaries, narrow-gauge railway context, fountains/wells/culverts, overhead structures and point features. No explicit fence class is established by the downloaded generic obstructing boundaries, so those are not promoted to verified fences/walls. Cartographic closing links/building division lines never become physical walls.

## World changes and limits

195,583native block/state operations independently verified:

-129k-class building edits:49,144wall voxels,61,894roof voxels including31,028native white wool slabs,17,632vertical roof-seam voxels.
-52,129boundary proxy blocks in the requested stone palette; one-block display heights, not surveyed wall heights. Paths/water/building footprints protected.
-14,631terrain-breakline surface textures, preserving measured terrain elevations.
-60fountain footprint rim blocks and24ground-level point-location marks; these are diagnostic representations, not invented fountain jets, culvert tunnels or mast geometry.
-60additional terrain-supported step transitions; every added transition has two-block clear headroom in the final world. Existing unresolved stair cases remain unresolved.
-Nine recorded procedural ground-cover blocks cleared within supported building footprints; accepted geometry preserved.

14,517conflicting native positions withheld instead of overwriting structures. New geometry uses the existing native palette codec/archive utilities; unknown-to-old-translator wool slabs preserved. Affected chunk heightmaps updated, original biome bytes retained, exported/re-extracted complete database identical. Source archive unchanged.

All13mapped bridge footprints audited: nine lack stable enough deck evidence, three lack bounded bank anchors, one satisfies the existing connected-deck test (the previously repaired bridge). Native preflight prevents blocked bridge additions. Final original bridge route still passes97-cell connectivity and headroom checks. No new uncertain bridge spans fabricated.

33spot heights compared against DTM: median absolute residual0.229m,max5.029m. No automatic terrain overwrite from outliers. Water polygons remain contextual unless already supported: no new guessed water levels/depths or underwater geometry. Unsupported overhead structures, rail geometry, culvert interiors and other insufficiently described features remain in the inventory with explicit status. “All” means all acquired features accounted for, not all converted into unsupported solid geometry.

## Deliverables and validation

World: `/workspace/shared/downloads/os-structures/Alton_All_OS_Features_Preview.mcworld`,3,358,977bytes. Adjacent JSON retains every actual block operation and per-feature status. Full CSV inventory: `/workspace/evidence/full-park-os-topography-2026-11-30/feature-inventory.csv`. Source count/classification/acquisition report: same directory `merged-report.json`.

15targeted acquisition, merge, roof, ground-cover and bridge regressions passed. Real native checks195,583, bridge connectivity and60new-step headroom checks passed. Minecraft-client testing remains outstanding. This supersedes the prior full-park OS texture preview for the added-geometry experiment while preserving its textures and foliage wherever not conflicting with supported buildings. Premium terms/redistribution rights remain unverified; no raw Premium geometry is committed publicly.
