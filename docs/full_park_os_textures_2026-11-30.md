# Full-park OS-only display, legacy styles disabled

Expanded OS class texture pass from the Gardens to the entire cached2048×1088m park grid. Paths/general manmade surfaces use the user's stone recipe; manmade roads use asphalt. These are OS-class rendering defaults, not verified real-world materials. Natural tracks, steps, bridge deck corridor and non-ground shapes are protected.

Disabled legacy reviewed-material styling and screenshot/area overlays in this preview. All5,061 legacy reviewed paving cells are covered by replacement targets. 275 outside OS surface coverage receive neutral plain stone rather than retaining old Mutiny Bay/entrance/Wicker Man colours. Training evidence/masks are retained unchanged. The render preset alongside this document records the policy; CLI defaults to full-park scope with legacy styling disabled, with explicit opt-out available.

429,107 targets,359,436 actual changed blocks; no native precondition skips. Already-matching targets need no writes. All changed names/states independently read from exported/re-extracted native records. Exact target-index set checked within each subchunk; all other native records and all heightmaps unchanged. Geometry, foliage, current wool roof slabs, stairs and bridge remain in place. Input world archive preserved. Output3,106,575bytes.

Reused existing native texture writer, with target-palette deduplication and per-subchunk readback caching to support park scale without repeated decompression or unnecessary palette entries. Six OS-class/recipe/texture regressions pass. No new training or independent physical-material validation; Minecraft-client test outstanding.

Deliverable `/workspace/shared/downloads/os-structures/Alton_Full_Park_OS_Textures.mcworld`, adjacent JSON exact edits/source hashes. Private plan `/workspace/evidence/gardens-os-premium-2026-11-29/os-full-park-texture-plan.json`. Scope is available cached park envelope, not guaranteed complete estate-wide provider coverage.
