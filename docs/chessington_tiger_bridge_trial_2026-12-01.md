# Chessington Tiger Rock bridge handling

The user identified the screenshot as Tiger Rock at Chessington, not Alton Towers. The nearest mapped footbridge to the public Tiger Rock location is TOID osgb5000005334195941. OS classifies it Building,Structure / Footbridge. The park generator gave Building priority, creating opaque walls, seam fills and white wool roofing. Bridge terms now take priority and are excluded from automatic building-envelope generation. New generation records them as requiring a separate deck/approach solution.

A targeted existing-world trial replaces only that feature's misclassified shell, protecting other building footprints. The lower terrain is around local Y98–99, while a stable upper DSM surface is around Y102.27. The trial retains the elevated level, quantized to a half slab top at Y102.5, rather than flattening it to the lower guest path. This upper return surface may be covering rather than deck: height identity and elevated entrance connections remain unverified. Bank-constrained interpolation was rejected because the apparent banks lie on the lower path.

`Chessington_Tiger_Rock_Bridge_Trial.mcworld` contains 125 connected slab cells at Y102.5; 275 obsolete shell blocks become air, and 30 additional shell positions become deck. All 400 native changes match the plan. Full subchunk comparison confirms all other voxels unchanged; every deck slab has the intended top height and two blocks of headroom. Biome bytes and archive readback pass. Classification and slab-top tests pass.

No terrain backing is excavated, hidden clearance inferred, rails/supports/ramps invented, or accurate deck material claimed. Normal stone slabs are an inspection material. The original world is retained. The trial must be visually matched to the user's Tiger Rock screenshot before treating this feature and elevation as confirmed. There is no Chessington raw-return point cloud in the currently cached sources; DSM is not a substitute for validated deck returns.

Public location reference: https://queue-times.com/parks/3/rides/64 — OSM coordinates 51.3484, -0.320772, used only for a nearby-feature search, not geometry dimensions or height.
