# Native Java export · milestone 2

Voxel Mapper Studio now writes native **Minecraft Java 1.20.4** worlds (DataVersion
3700), either as a world folder or a ZIP containing one top-level world folder.
Bedrock native export remains unavailable. Java output is validated structurally and
read back block by block before publication. A Minecraft game launch has not been
tested; this is a development release rather than a compatibility certification.

## Desktop

Select Java Edition, then choose **Java 1.20.4 · ZIP world** or **World folder** under
Output format. The default is ZIP. Generation keeps the existing source evidence,
then composes blocks, writes Anvil chunks, validates the output and publishes it.
The live native chunk/block counters originate from actual writer/readback events.
**Voxel evidence only** skips native export. Bedrock selection permits only that
mode and explains the native exporter is unavailable.

The result is `java-world.zip` or `java-world/` inside the reconstruction directory.
Use **Open output folder** in Generation Studio or **Files** in World Library.
`export-validation.json` records the target version, blocks/chunks read back and
validation results. A failed/cancelled export retains reconstruction evidence and
never publishes its incomplete staging world. Pausing remains cooperative; cache
reuse and reconstruction history still work.

## Existing reconstruction data

No new API requests are needed to export existing mapper output:

```sh
voxel-mapper-export --input output/my-reconstruction --output output/MyWorld.zip --name "My World"
# Omit .zip for a native world folder:
voxel-mapper-export --input output/my-reconstruction --output output/MyWorld --name "My World"
```

The command verifies the source voxel checksum against the quality report. It
requires one-metre voxel resolution and refuses existing output paths. To run from
an editable checkout before updating console scripts:

```sh
python -m voxel_mapper.studio.export_cli --input output/my-reconstruction --output output/MyWorld.zip
```

## Import

1. Extract the ZIP. Locate the folder containing `level.dat`, `region/` and
   `voxel-mapper-export.json`.
2. Close Minecraft. Copy that folder into the Java Edition `saves` directory
   (usually `%APPDATA%\.minecraft\saves` on Windows).
3. Open it with **Java 1.20.4**, using a copy when testing other versions.

Worlds use Creative mode. New surrounding overworld chunks generate empty terrain,
so mapped geometry is not surrounded by invented scenery. The Nether and End retain
normal vanilla generators if visited. Lighting and omitted heightmaps are computed
by Minecraft on load. No measured terrain or artificial foundation is added.

## Composition and accuracy

The source stream is unchanged and may contain overlapping attributed records.
A disk-backed SQLite spool composes one block at each location. Priority is:
attraction > generic structure > building > water > path > parking. Last record wins
a tie. The manifest records input counts, composed counts, source counts, confidence
counts and the exact policy. This is an explicit export policy, not source verification.

Engine Z points north; native Z points south. Cell reflection is `z_native=-z_source-1`.
X still points east. Export preserves all relative heights and metre scale, applying
a disclosed vertical offset to fit the Java range. It normally places minimum height
at Y=64, lowering the offset when necessary to reserve spawn headroom. More than
382 vertical block layers is rejected, never compressed. No claim is made that the
source projection or assumed heights are surveyed accurate.

The default feature palette is intentionally **inferred**:

| Feature | Java block |
| --- | --- |
| Building | stone_bricks |
| Path | gray_concrete |
| Parking | black_concrete |
| Water footprint | water (level 0; not surveyed depth) |
| Structure | stone |
| Attraction | orange_concrete |

All these assignments remain labelled inferred in the manifest. The shared block
model and Java registry additionally support terrain blocks, oak logs/leaves,
short grass, slabs, stairs, oak fences and water states. Invalid/unknown states fail
closed. Arbitrary block entities, other species/materials and a custom-palette editor
are not yet supported. Do not treat this palette as the original requested accurate
material-classification system.

OSM-based results retain source licence identifiers and attribution guidance.
Review ODbL obligations before redistributing derived worlds. Evidence artifacts
stay alongside the native world; raw acquisitions and credentials are not packaged.

## Validation and independent checks

The runtime checks ZIP CRC/path safety (when packaged), level metadata, region-sector
bounds and overlap, compression, region/chunk coordinate agreement, every section,
biome palette, complete block states, and a canonical per-chunk digest against the
composed input. Missing chunks, changed blocks and unrecognised states fail export.
Validation and composition use bounded per-chunk memory; ZIP region reads spool to
disk instead of repeatedly decompressing backwards seeks. Publication uses staging
on the destination filesystem; ZIP publication cannot replace an existing file.

```sh
python -m unittest discover -s tests -v
# Requires desktop optional dependencies and public OSM connectivity/cache:
python scripts/desktop_check.py --live --export --artifacts output/java-desktop-check
# Optional independent Node reader, not part of the application's runtime:
npm ci --prefix tests/interoperability
node tests/interoperability/check-java.cjs output/MyWorld
```

The independent checker uses Prismarine's Anvil/NBT reader and Minecraft block
registry, without importing the Python writer or decoder. It reads every block in
every expected chunk and compares counts and state digests. It is a compatibility
check against another implementation, not an actual Minecraft client/server test.

On 2 December 2026, the real Elizabeth Tower desktop flow wrote 22,116 source records,
then exported **21,464 composed blocks across 69 chunks**. Python readback and the
independent Prismarine reader both matched all chunk digests. Desktop WebGL and the
QWebChannel worker integration passed with no JavaScript console errors. The same
source evidence retained 122 accuracy findings and four skipped OSM relations.

## Remaining edition work

Bedrock needs its own edition state translation, LevelDB subchunk writer, world
metadata, .mcworld packaging and independent chunk readback. The Java writer is not
reused as a falsely labelled .mcworld. Windows LevelDB dependencies and an actual
Bedrock import must be validated before enabling that export target. Windows native
installer/signing and game-client testing are also still outstanding.
