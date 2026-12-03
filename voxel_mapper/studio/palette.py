"""Explicit canonical palette, targeting Java 1.20.4. Unknown states fail closed.

These are export choices, not evidence of real-world materials. The reconstruction
adapter always marks its feature-kind choices as inferred.
"""

# Defaults form the complete Java state set. The allowlists deliberately cover only
# tested families; this is not a claim to support every Minecraft block.
SIMPLE = {"air", "stone", "dirt", "sand", "gravel", "clay", "cobblestone",
          "stone_bricks", "gray_concrete", "black_concrete", "orange_concrete",
          "oak_planks", "glass", "short_grass"}
SCHEMAS = {name: {} for name in SIMPLE}
SCHEMAS.update({
    "grass_block": {"snowy": ("false", "true")},
    "water": {"level": tuple(map(str, range(16)))},
    "oak_log": {"axis": ("y", "x", "z")},
    "oak_leaves": {"distance": tuple(map(str, range(1, 8))), "persistent": ("true", "false"), "waterlogged": ("false", "true")},
})
for name in ("stone_slab", "oak_slab", "stone_brick_slab"):
    SCHEMAS[name] = {"type": ("bottom", "top", "double"), "waterlogged": ("false", "true")}
for name in ("oak_stairs", "stone_brick_stairs"):
    SCHEMAS[name] = {"facing": ("north", "south", "east", "west"), "half": ("bottom", "top"),
                     "shape": ("straight", "inner_left", "inner_right", "outer_left", "outer_right"), "waterlogged": ("false", "true")}
SCHEMAS["oak_fence"] = {key: ("false", "true") for key in ("east", "north", "south", "west", "waterlogged")}

# Higher priority wins; ties use the last source record, preserving a deterministic
# result for a given evidence stream. Original records are never modified.
FEATURE_PALETTE = {
    "parking": ("black_concrete", 10), "path": ("gray_concrete", 20),
    "water": ("water", 30), "building": ("stone_bricks", 40),
    "structure": ("stone", 50), "attraction": ("orange_concrete", 60),
    "terrain": ("grass_block", 0), "ground": ("dirt", -1),
}

def java_state(name, states=()):
    short = name.removeprefix("minecraft:")
    if short not in SCHEMAS or name not in (short, "minecraft:" + short):
        raise ValueError(f"Unsupported Java 1.20.4 block: {name}")
    supplied = dict(states)
    if len(supplied) != len(states) or not set(supplied).issubset(SCHEMAS[short]):
        raise ValueError(f"Unknown or repeated block state on {name}")
    result = {key: supplied.get(key, values[0]) for key, values in SCHEMAS[short].items()}
    if any(value not in SCHEMAS[short][key] for key, value in result.items()):
        raise ValueError(f"Invalid block state on {name}")
    if short.endswith("_slab") and result["type"] == "double" and result["waterlogged"] == "true":
        raise ValueError("Double slabs cannot be waterlogged")
    return "minecraft:" + short, result

def verify_java_state(name, states):
    canonical_name, canonical = java_state(name, tuple(states.items()))
    if name != canonical_name or states != canonical:
        raise ValueError("Incomplete or noncanonical block state")
