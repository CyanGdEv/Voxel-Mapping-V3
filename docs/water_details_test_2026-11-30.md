# Alton terrain water details test

The existing OS integration inventoried watercourses but did not build their
channel geometry. This derivative restores mapped open channels using OS areas
and lines, then follows the existing EA-derived ground height grid.

Deliverable: `Alton_Terrain_Water_Details.mcworld`.
World title: `Alton Towers - V3 Streams and Cascades`.
Baseline: `Alton_Solid_Geometry_White_Roofs.mcworld`.

## Construction

- 7,500accepted watercourse columns across the acquired park extent, including
  the Gardens channels. Polygon geometry stays mapped; line widths are explicit
  one-block quantization proxies.
- Existing water elevations retained. New channels use a one-block shallow bed
  proxy below the voxel terrain surface, with a solid supporting bed and native
  bank containment checks. This is not measured water depth.
- 1,496falling-water riser voxels join neighbouring mapped wet cells across local
  DTM height steps of at most6blocks. These are inferred cascade profiles, not
  detailed surveyed rock faces. No unresolved larger drops remain in this plan.
- 5,453water blocks added/updated;3,121air-clearance edits remove shallow-channel
  terrain tops or low vegetation. No culvert tunnels are invented.
- 89mapped path/building crossing columns,49non-natural conflicts and10open-bank
  columns withheld. Protected decks, steps and headroom retained.
- The one explicitly labelled OS waterfall lip has no accepted mapped channel
  connection and remains a review item rather than an isolated water curtain.
- Nemesis has no mapped watercourse/waterfall in the acquired OS evidence around
  the ride. Its themed cascade is not fabricated; supplementary geometry is needed.

## Verification

Every8,574accepted edit passed native name/state readback and archive roundtrip.
Full target audit checks12,117water/clearance targets and all1,755protected
navigation voxels: zero mismatches, unsupported beds, open source-bank edges or
changed protected cells. Fluid simulation has not been tested in Minecraft.
Ten focused tests pass, including a miniature mapped stream that creates a
cascade while preserving a crossing path and the one-block excavation limit.

`reconstruct_water_details.prepare` retains per-feature geometry/elevation/
material confidence, source hashes, channel profiles and withheld statuses.
`ground_foliage_preview.export` now optionally sets a distinct world title through
native NBT metadata, without loading/saving newer wool slabs through Amulet.
Previous roof/wall geometry and unrelated native records remain intact.
