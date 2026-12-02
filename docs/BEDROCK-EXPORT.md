# Native Bedrock export · milestone 3

Studio now writes **Bedrock 1.20.50** native LevelDB world folders and `.mcworld`
archives. Archive integrity, native database checksums, every subchunk and typed
block-state digests are validated before publication. Actual Minecraft client
import has **not** been verified here. Windows x64 compilation and frozen desktop /
export checks now pass on a Windows 2022 runner; see [the build report](WINDOWS-BUILD-VALIDATION.json). This is a development
milestone, not a production compatibility certification.

## Enable the optional native storage component

Java export and the mapper remain usable without native Bedrock storage. The
application detects the component at launch and offers native Bedrock output only
when it can load the correct library. Missing storage is rejected before any data
acquisition or API request. Restart Studio after installing the component.

The repository includes a separate native package with a BSD LevelDB fork, bundled
zlib, and a small Python C ABI adapter. Neither Amulet nor Node is required at
runtime. No system LevelDB fallback is used: ordinary LevelDB does not support the
Minecraft compression format.

Windows source development requires Python 3.11+, an x64 C/C++ toolchain (Visual
Studio Build Tools with **Desktop development with C++**) and Node for building the
frontend. Run from an x64 Native Tools prompt so the compiler is discoverable:

```powershell
python -m venv .venv
.\.venv\Scripts\python -m pip install .\native\bedrock_storage
.\.venv\Scripts\python -m pip install -e ".[studio]"
npm ci --prefix studio/frontend
npm run build --prefix studio/frontend
.\.venv\Scripts\voxel-mapper-studio
```

CMake and its Python build backend install in build isolation. zlib is bundled;
there is no separate zlib SDK or Node runtime requirement for the storage package.
Windows source compilation and the frozen native export checks passed on a Windows
2022 runner. End-user GPU drivers and actual Minecraft imports remain separate tests.

On Linux, use `.venv/bin/python` and a C/C++ toolchain. This Cloud environment had
compiler variables pointing to unavailable Clang, so the successful native build was:

```sh
CC=gcc CXX=g++ .venv/bin/python -m pip install ./native/bedrock_storage
```

A native wheel is platform-specific. A Linux wheel cannot enable Bedrock on Windows.
The main Studio wheel remains platform-independent; distribute the matching native
component with future platform installers. macOS builds are also unverified.

## Create or export a world

In Studio, choose **Bedrock Edition**, then **Bedrock 1.20.50 · .mcworld** or **World
folder**. Native output is saved as `bedrock-world.mcworld` or `bedrock-world/` in
the reconstruction directory, alongside the original evidence and quality report.
**Voxel evidence only** remains available when the storage component is absent.

Existing reconstruction output can be exported with no new acquisition:

```sh
voxel-mapper-export --input output/my-reconstruction --output output/MyWorld.mcworld --name "My World"
# Native Bedrock folder needs an explicit edition:
voxel-mapper-export --edition bedrock --input output/my-reconstruction --output output/MyBedrockWorld
```

`.mcworld` implies Bedrock; other output paths default to Java unless `--edition`
is specified. A Java export cannot be falsely labelled `.mcworld`. Bedrock ZIPs
must use the `.mcworld` suffix; ZIP contents place `level.dat` and `db/` at the root,
without Java's enclosing world folder. Existing destinations are refused.

To try the draft in Minecraft, back up your worlds, open the `.mcworld` with Bedrock
Edition and review the result. Target 1.20.50; newer clients may upgrade the world.
This import step has not yet been tested. The exported world uses Creative mode and
a flat generator with no terrain layers around the mapped area. No invented ground
or support platform is added. Lighting and game-derived geometry may change on load.

## Format and validation

* `level.dat`: header/storage version 10, little-endian NBT, protocol 630 and target
  version fields. Source scale, coordinate reflection and vertical offset use the
  same policies as [Java export](JAVA-EXPORT.md).
* Database: native LevelDB with raw DEFLATE compression (tag 4), synced chunk batches
  and compaction before close. Plain JSON, ZIP-only simulations and Java chunks are
  never presented as Bedrock storage.
* Chunks: version 40, signed little-endian X/Z keys, signed subchunk Y, subchunk v9,
  X–Z–Y cell order, padded 32-bit palette indices and typed little-endian NBT states.
* Waterlogging: solid in primary storage, source water in secondary storage. The
  manifest records separate counts/digests, so a missing liquid layer fails readback.
* Data3D: a derived heightmap, plains biome storages, finalization and blending
  metadata. These are export scaffolding, not measured terrain/biome evidence.
* Validation reopens a database **snapshot** with checksum verification so checking
  an already exported world does not modify its database housekeeping files.
* All expected chunk keys must exist, no untracked keys may appear, and every
  decoded primary/secondary state must match the composed input digest. Archive
  duplicate paths, symlinks, traversal, malformed headers, truncated NBT, corrupt
  database tables and unsupported states are rejected. Validation is for our export
  snapshots; worlds subsequently changed by Minecraft are not expected to retain
  matching manifests.

Publication occurs only after validation, from a staging directory on the output
filesystem. Cancellation or failure retains voxel evidence but publishes no partial
world. Pausing remains cooperative at safe boundaries, including validation steps.

## Materials and translation limits

Feature-kind material choices remain **inferred**, using the same explicit palette
and overlap priorities as Java. OSM geometry is not evidence of stone bricks,
concrete, measured water depth or surveyed accuracy. Original voxel records and
source attributions are retained. Read the quality report before sharing.

The translation registry covers the current terrain/feature palette, oak planks,
logs, persistent leaves, grass, source/flowing water levels, slabs, straight stairs
and unconnected oak fence states. Waterlogged slabs/stairs/fences/leaves use actual
secondary liquid storage. Bedrock dynamically computes connection/corner geometry.
Explicit Java stair corner shapes, fence connection states, snowy grass and
nonpersistent/nondefault-distance leaves are refused because this adapter cannot
preserve them as stored Bedrock states. Unknown names, properties, values and NBT
property types fail closed. No arbitrary fallback block or block-state substitution
is allowed. Custom palettes and other block families remain future work.

## Verification

```sh
python -m unittest discover -s tests
# Native tests are skipped if the optional component is missing. To require it:
python -c "from voxel_mapper.studio.bedrock_storage import require_storage; require_storage()"
python scripts/desktop_check.py --live --export --edition bedrock --artifacts output/bedrock-check
# Optional independent reader; not needed to run Studio:
npm ci --ignore-scripts --prefix tests/bedrock_interoperability
node tests/bedrock_interoperability/check-bedrock.cjs output/MyBedrockWorld
```

The independent checker uses Node LevelDB bindings, Prismarine's separate subchunk
and NBT decoder, and Minecraft Data's Bedrock 1.20.50 registry. It imports no Python
writer, codec, state translator or C ABI wrapper. It validates every expected
primary and secondary storage digest and checks every palette state against that
registry. Its kernel-version-based upstream prebuild lookup can fall back to a
shipped binary for the same OS/CPU only after Node verifies that binary loads.
This development-only Node dependency is not shipped with Studio.

On 2 December 2026, the real Elizabeth Tower desktop run reconstructed 22,116 source
records and exported **21,464 composed blocks across 69 chunks**. Python and the
independent reader agreed on all chunks. The supported-state fixture exercised
85 canonical assignments (84 non-air blocks) and 24 secondary liquid cells; 188
unsupported/invalid combinations were rejected. All **54 automated tests passed**
with the native component installed. The native Qt flow had no JavaScript errors.
Linux software WebGL was used; no native GPU/Windows performance claim is made.

## Provenance and dependency sources

World metadata preserves source licence identifiers and inferred-material labels;
raw downloads, credentials and API keys are not included in the archive. OSM-derived
outputs require attribution and review of ODbL redistribution obligations. Data
publicly accessible elsewhere is not automatically licensed for redistribution.

Storage sources and full third-party licences are retained under
[`native/bedrock_storage`](../native/bedrock_storage/VENDOR.md). Format/compatibility
references include [Hive Games' MIT-licensed Chunker](https://github.com/HiveGamesOSS/Chunker)
(commit `e11d653773c206d8fc524856b8606d3cf0291540`), including its actual Bedrock metadata
fixture and public integration worlds, and
[Minecraft Data's Bedrock registry](https://github.com/PrismarineJS/minecraft-data).
These informed interoperability checks; the application does not depend on Chunker.
