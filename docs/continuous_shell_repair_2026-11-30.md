# Continuous building shell repair

User reported excessive holes in the full OS building preview. Audit found a construction defect: each façade column was conditional on its own accepted roof pixel. Missing roof samples therefore removed complete wall strips. Thin diagonal centre-sampled boundaries also missed wall-contact cells; large roof-height steps lacked vertical joining faces.

Fixed façade generation independently of per-cell roof acceptance. Continuous boundary supercover follows the surveyed wall line, with roof-supported heights where available and OS AbsH2 eaves heights where roof sampling fails. Boundary quantisation may occupy any metre cell touched by the survey line; this is up to a one-block thickness approximation, not a new footprint simplification. Courtyard boundaries get walls; courtyard voids never get roofs. Archways/ruin protections remain.

Roof interpolation uses original same-feature supports only: at least six non-collinear supports within5m, nearest support within2m, slope at most1.25:1, 90th-percentile fit residual at most0.4m and maximum0.75m, plus plausible clearance above terrain. No generated point becomes an anchor. Vertical faces join neighbouring supported roof levels with at most12m difference; façades under the roof are continuous. This is supported geometric inference, not architectural ground truth.

## Executed world audit

Within the newly supported skin target:

| Audit | Before empty voxels | After empty voxels |
|---|---:|---:|
| Facades (72,534 target cells) |37,732|0|
| Roof/vertical roof seams (88,826 target cells)|4,133|0|

Placed41,873verified blocks:37,740grey wool walls,3,790white wool and343native white wool slabs. Some additions replace recorded procedural foliage; prior solid geometry remains untouched.8,043conflicting/already-solid candidate positions retained. All placed block names/states verified from re-extracted database; complete archive/database roundtrip passed. Source archive unchanged.

This does NOT certify every building closed:3,730footprint roof cells and56wall columns still lack supported reconstruction. Insufficiently supported building features remain withheld. No flat roof/ceiling was invented to hide those gaps. Existing courtyards/protected openings remain open.

Connected97-cell bridge still passes connectivity/headroom checks. Previously placed step transitions, including the60added OS transitions, have no new headroom obstruction. Ten roof/ground-cover/bridge regressions pass, including a synthetic missing-roof-corner case that must retain its eaves-supported façade and an explicit courtyard roof-exclusion test. Minecraft-client testing outstanding.

Deliverable `/workspace/shared/downloads/os-structures/Alton_Building_Shells_Continuous.mcworld`,3,380,200bytes. Adjacent JSON includes the before/after skin audit, exact edits and unresolved feature records. Private plan `/workspace/evidence/full-park-os-topography-2026-11-30/shell-continuity-repairs.json`. This retains full-park OS texture defaults and existing features/foliage outside the repaired shell cells.
