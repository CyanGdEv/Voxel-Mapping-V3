# Grass, paths and plaza surface preview — 2026-11-29

The ground preview now uses grass across the earlier broad woodland-floor dirt
placeholder, stone for surveyed paths and manmade hardstanding, and existing
reviewed paving materials at their exact labelled cells. The original dirt style
was contextual display, not evidence that exposed soil covered the woodland.
This is a corrected inspection palette, not a newly trained material model.

The same completed private MasterMap acquisition supplies 594 candidates.
Ground-material mode renders **562 polygons**: 203 paths, 122 manmade roads and
237 General Surface/Manmade polygons. Their **235 polygon holes** are retained.
The broad manmade surfaces are shown as generic stone hardstanding/plaza
previews; exact role and material remain uncertain. Eleven bridges and 21
natural-track contexts remain withheld. No further API requests were needed.

Actual top blocks:

| Display | Cells |
|---|---:|
| Grass | 1,754,466 |
| Generic stone paths/hardstanding | 425,386 |
| Reviewed stone paving / stone bricks | 1,198 |
| Reviewed brick paving | 1,986 |
| Reviewed asphalt / gray concrete | 18 |
| Reviewed unspecified paving / smooth stone | 1,859 |
| Water | 43,311 |

All **5,535 original reviewed target cells** stay byte-identical. Fine reviewed
paving overrides generic stone only at its labelled positions; it is not
propagated across an entire polygon. No accepted labels, field material accuracy,
model improvement or fully resolved plaza classification is claimed.

Geometry and elevations reuse the preceding surveyed-paving alignment: 1m
EPSG:27700 terrain grid, EA 2022 bare-earth elevations, native 98m vertical
translation and the existing corrected water context. Newly displayed
hardstanding is draped onto terrain; it does not establish a surveyed slab level
or staircase profile. Trees/buildings/rides remain absent in this ground-only
world. Original worlds and datasets remain unchanged.

`Alton_Grass_Paths_Plazas_Preview.mcworld`: **1,691,962 bytes**.
SHA-256: `d5c2de31a5d7af3245f82c47778bf64912208db417ee7fc1c09e60d17a8de5da`.
Spawn **2904,84,420**. Independent native checks cover every 2,228,224 surface
and height entries and all support geometry; expected/actual nonair counts are
both 169,006,227. ZIP/reopening/copied-download SHA checks pass. Minecraft client
import/render/physics/play/save remains untested. The PNG is a data-derived
shaded map, not a Minecraft screenshot.

The revised four-test paving suite passes and includes grass-floor correction,
reviewed brick preservation, stone hardstanding, hole/bridge protection and
unchanged training targets. Full working-tree suite passes 135 tests with 11
optional native skips, including separate ongoing surface-mesh work. Ground
materials are an opt-in mode so the preceding default-stone path view remains
reproducible.

```bash
python -m tools.prepare_surveyed_paving --ground-materials \
  --survey "$PRIVATE_SURVEY_CACHE" --base "$CORRECTED_WATER_GROUND_PAYLOAD" \
  --dtm "$ORIGINAL_DTM" --output "$FRESH_MATERIAL_PAYLOAD"
```

Export/verify using the preceding surveyed-paving report's existing ground-only
native commands. Detailed counts and native receipts are in the matching JSON.
Grass beneath vegetation and broad stone hardstanding are explicit preview
defaults; reliable imagery/reviewed masks/planning evidence are still needed for
fine material boundaries. Premium OS terms/derivative redistribution rights
remain unverified. Contains OS data © Crown copyright and database right;
Environment Agency terrain attribution/source provenance remain retained.
