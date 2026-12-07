# Voxel Mapper Studio — backend port

> **Phase 55 desktop backend port candidate:** the desktop now uses the advanced EA 1m DTM/DSM, LiDAR, OS geometry and material pipeline. Read [Windows candidate setup](docs/WINDOWS-PHASE55.md) and [source/parity validation](docs/PHASE55-BACKEND-PORT.md). [Draft PR #188](https://github.com/CyanGdEv/Voxel-Mapping-V3/pull/188) records the remaining release gates. Foundation CLI documentation below is retained for legacy compatibility.

Evidence-backed real-world voxel mapping, runnable in GitHub Actions. This initial implementation uses a local metric projection and a default voxel size of one metre. It is a foundation, **not yet a complete high-detail theme park reconstruction system**.

## Voxel Mapper Studio (development milestone)

A local Qt desktop shell now wraps the existing engine with map selection, search,
layer controls, budgeted acquisition, background jobs and real GPU voxel previews.
See [setup and validation](docs/STUDIO.md) and [repository audit / architecture](docs/STUDIO-ARCHITECTURE.md).
Native Java 1.20.4 world folders and ZIP exports now pass chunk/block readback validation.
See [Java export and import instructions](docs/JAVA-EXPORT.md). Native Bedrock 1.20.50 LevelDB/.mcworld export is also available with the optional
storage component; see [Bedrock setup and validation](docs/BEDROCK-EXPORT.md).

## Standalone Windows executable

**[Download VoxelMapperStudio.exe for Windows x64](https://github.com/CyanGdEv/Voxel-Mapping-V3/releases/download/v3.3.0-backend-port.2/VoxelMapperStudio.exe)**


The Windows x64 development executable bundles Python, Qt, the interface and native
Bedrock storage. No Python, Node or compiler is needed to run it. See
[Windows build/run instructions](docs/WINDOWS-EXE.md) and the
[verified build report](docs/WINDOWS-BUILD-VALIDATION.json). It is unsigned.

## Run in Actions

Open Actions → Voxel Mapper 3.1 → Run workflow. Supply a committed JSON configuration path and optionally a committed GeoJSON input path. Without GeoJSON, the workflow requests public OpenStreetMap geometry from Overpass. Download the resulting artifact and inspect `quality-report.json` before using the map.

`examples/area.json` is a small demonstration bounding box, not a surveyed theme park boundary. Strict mode deliberately fails when features contain assumptions, invalid geometries, skipped relations, or no usable features. Artifacts are retained on strict failure so evidence can be reviewed. Disable strict only to generate an explicitly approximate draft.

## Local execution

```sh
python -m pip install .
voxel-mapper --config examples/area.json --output output
python -m unittest discover -s tests -v
```

For curated data, add `--features path/to/features.geojson`. GeoJSON coordinates must be WGS84 longitude, latitude. Register every feature's `source_id` in the configuration's `sources` array with an `id`, `url`, and `license`. Optional source metadata such as survey date, positional accuracy, and vertical datum is preserved in the report. These declarations are attribution records, not independent verification of the source's truth or licence permissions.

Feature properties:

| Property | Purpose |
| --- | --- |
| `source_id` | Required registered evidence source |
| `kind` | Building, path, parking, water, attraction, or structure |
| `height_m` | Extrusion height in metres |
| `base_elevation_m` | Base altitude in a common user-selected vertical datum |
| `width_m` | Width for line geometry |

Missing height, elevation, and line width produce warnings. OSM height tags are accepted when numeric. A building footprint alone cannot establish roof shape, windows, interiors, or themed facades. Bridges require explicit base elevations and heights; generic OSM geometry alone cannot establish deck clearance. Planning proposals must not be treated as evidence of as-built conditions.

## Outputs and limits

- `voxels.jsonl`: streamed feature-attributed voxel records; x east, y up, z north. Coordinates describe voxel grid indices; multiply by `voxel_size_m` for metres. Overlapping features remain separate records for downstream composition.
- `features-local.geojson`: clipped geometry in the local projected CRS, which is recorded in the report. This is not RFC 7946 WGS84 GeoJSON.
- `quality-report.json`: assumptions, invalid features, skipped OSM relations, source records, CRS, counts, and voxel file checksum.
- `input.geojson` and `osm-raw.json` when applicable: retained input evidence.

The reconstruction engine extrudes footprints and buffered lines. Java worlds can be created through Studio or `voxel-mapper-export`; Bedrock worlds use the optional native storage component described above. The engine does not reconstruct meshes or coaster track, ingest raster terrain/LiDAR, discover planning applications, or independently compare multiple datasets. It does not guarantee all real-world features are present. Strict success establishes the implemented checks passed; it does not certify survey accuracy or completeness. Projection distortion and voxel quantisation limit accuracy, and feature edges are sampled at voxel centres.

Area and voxel budgets limit Actions resource consumption. Large locations should be divided into smaller areas. Input antimeridian areas must be split. Network outages fail the run rather than silently substituting fabricated geometry.

## Required next stages for accurate theme parks

1. Regional terrain adapters with explicit horizontal/vertical CRS, nodata and coverage checks; LiDAR ground classification where available.
2. Full multipolygon assembly, bridge deck and tunnel modelling, layered paths, parking markings and measured building roofs.
3. CityGML, mesh and point-cloud ingestion with licensing and acquisition metadata.
4. Planning drawing discovery, scale extraction and georeferencing against surveyed control points; distinguish proposed, approved and as-built data.
5. Theme park attraction geometry and custom structures from measured evidence; uncertainty masks for unavailable features.
6. Independent validation against control points, coverage and positional error thresholds, and dated source conflict resolution.
7. Tiled Minecraft export and end-to-end comparison against an independently surveyed pilot park.

Public availability varies by jurisdiction. A system can support arbitrary locations while honestly reporting unavailable evidence; it cannot guarantee equally detailed reconstruction everywhere.


---

# Planning, aerial and ride-reconstruction research line

The sections below come from the October research line (planning drawings, aerial supervision, Wicker Man reconstruction) merged into the desktop/backend line above.

## Windows desktop and CPU learning

[Queue area beneath the theming](docs/queue-area-below-theming.md) now paves the user-identified white circle beneath Envelope 1 as queue space, replacing the previous lone note marker. The upper purple limit remains; internal queue lanes, entrances and floor levels are unconfirmed.

[Theming envelopes and queuing below](docs/theming-envelopes-and-queue-below.md) now retain both Wicker theming limits, their printed upper levels and Envelope 1’s separate queue-below relationship. Purple outlines and a yellow note marker are included in the world; no solid building, queue route or physical height is inferred.

[Games, toilets and Wicker Man markings](docs/wicker-plan-markings.md) add reviewed source boundaries and ground-level orange alignment, blue side guides and brown support-frame wool to the current area world. These remain flat plan markings; blue sides are display offsets and ride heights are unresolved.

[2D building boundary review](docs/planning-building-boundaries.md) now adds labelled source-fill footprints to the existing linework proposals, merges duplicate paints and marks the resulting boundaries in blue in area-world previews. The current Wicker replay has eight proposals, with heights and physical identity unresolved.

[Current geometry world](docs/planning-geometry-world.md) exports recovered paving with reference-style rock edging and oak fences on paths narrower than four blocks. It is a flat Bedrock prototype with building footprint markers; surveyed terrain and detailed buildings remain unresolved.

[Gap boundary defaults](docs/planning-gap-boundaries.md) apply the requested rule: enclosed paving gaps receive assumed rock edging unless explicit claims override it. Planting interiors stay intact; building interfaces are separated, and assumptions do not become training truth or generated world blocks.

[Existing and proposed paving](docs/planning-existing-paving.md) now recovers solid fills and original compound PDF fill rules as well as hatches. Wicker's review covers 24 existing and 19 proposed paving fills, about 5.25 times the previous blue area, while withholding same-colour annotation backplates. Physical visibility and registration still block world promotion.

[Complete long-curve scopes](docs/planning-complete-curve-scopes.md) retain original strokes that cross the label search windows, preserving their full controls and paint provenance. Wicker's long red strokes are now available for review; curve intersections and physical path interpretation still block new path generation.

[Open curved source networks](docs/planning-open-curve-networks.md) recover review-only rings from separate original strokes and expose unresolved curved connections on the source drawing. Straight source intersections and exact curve-endpoint joints are supported; Wicker still needs curve-intersection and physical path interpretation before new paths can be generated.

[Closed curved boundary review](docs/planning-curved-boundaries.md) retains original Bézier controls, holes and bounded display approximations in a separate planning overlay. Curved trees and legend symbols remain unclassified; these records cannot create paths or world geometry.

[Whole native annotation context](docs/planning-annotation-context.md) prevents split instructions, titles and material notes from becoming feature labels. Wicker excludes eight such fragments while retaining all four building-footprint and two material-surface proposals. Genuine path boundaries and building heights remain unresolved.

[Original building-name context](docs/planning-building-name-context.md) recognises the split “COURTYARD TAVERN” annotation without treating its first word as a plaza. Wicker now retains four building-footprint and two material-surface proposals. Heights, roofs and a verified path network remain unfinished.

[Complete tiled plan previews](docs/tiled-area-world-previews.md) export the full 196×115 nominal metre Wicker layout as one Bedrock world, preserving all five proposals and their spacing. Saved ground, feature cells, headroom and archive checks pass within the unchanged total write budget. This is a flat inspection map; detailed buildings and verified paths remain unfinished.

[Coalesced shared-source recovery](docs/coalesced-surface-recovery.md) completes Wicker’s 46 label windows in 14 regions within the existing limits. Its first shared nominal layout has three building-footprint and two material-surface proposals; the subsequent tiled preview stage resolves the export-size hold.

[Original PDF text transforms](docs/source-text-transforms.md) preserve word scaling without loosening glyph checks. The Wicker title now passes and supported surface labels increase from 9 to 46/134; the subsequent coalesced recovery stage resolves that regional limit.

[Paper-qualified planning scales](docs/planning-paper-scale-context.md) recover original title/scale fragments and select nominal scale by the original ISO paper. The original-transform stage now supports the previously withheld Wicker title.

[Regional surface recovery](docs/regional-surface-recovery.md) replaces the encompassing fine scan with bounded label windows and shared original-page paint data. The earlier nine-label Wicker replay completed nine windows within the existing candidate limit; the later transform stage exposes a larger supported inventory requiring further bounded recovery.

[Original-colour planning labels](docs/coloured-planning-labels.md) verify supported coloured text against original glyph shape and RGB evidence. The Wicker development replay improves supported surface/material labels from 3 to 9 out of 134, while complete area geometry remains unresolved.

[Shared building and path layouts](docs/planning-area-layouts.md) preserve relative positions in one nominal plan frame, recover fine labelled surface boundaries and report contacts, overlaps and gaps. **Export plan layout** creates a checked flat Bedrock map with paving and yellow building footprint markers. Building heights and complete real-area reconstruction remain unresolved; retained Alton source replays still expose text and boundary blockers.

The [component measurement stage](docs/planning-component-measurements.md) produces nominal plan previews and compares explicit printed container sizes across linked drawing sheets. It reports mismatches without stretching source geometry; missing height and cross-view scope keep 3D building generation withheld.

[Section profile evidence](docs/planning-section-profiles.md) adds labelled source-polygon spans from inferred section views. The Woodcutters Section A–A profile is retained as an unassigned nominal measurement; physical building height and floor-plan correspondence remain unresolved.

[Section to plan diagnostics](docs/planning-section-correspondence.md) retain original sheet-reference circles and competing component hypotheses. Numeric view references and similar widths cannot silently assign a section profile or building height.

[Conditional 3D design massing](docs/planning-design-massing.md) turns visible row-group dimensions and eaves heights into rotatable local previews and GLB models. Both meanings of ambiguous row spacing are retained; complete roofs, individual cabin identity and park placement remain unresolved.

[Planning world downloads](docs/planning-world-downloads.md): select a completed planning job in the Windows app and choose **Export preview worlds**. This creates separate Bedrock `.mcworld` downloads for both spacing interpretations, with flat display terrain, supported spawn and saved-block/archive checks. These are local surface-envelope prototypes; canopy, openings, paths and surveyed park placement remain unresolved.

[Learning from retained studies](docs/retained-study-learning.md) began with 127 source-paired component examples from 17 original PDFs and a separate CPU image recognizer. Exact source traces, masks, conditional 3D context and source-connected evaluation remain distinct. The first real source-held-out accuracy was 9.4%; the checkpoint remains research-only.

[CPU component outline learning](docs/study-vision-learning.md) adds a higher-resolution convolutional class/mask experiment and expands the portable dataset to 148 examples from 23 verified PDFs, including reviewed paths, paving and labelled plazas. On the unchanged first 127-example benchmark, the CNN scored 7.1% versus the previous classifier's 9.4%, and its mask overlap was below a training-only template. These research results do not demonstrate an accuracy improvement or autonomous building generation.

[Wider context and pretrained CPU features](docs/study-context-transfer.md) improve the current 148-example neural benchmark: record-average whole-crop mask IoU rises from 0.265 to 0.438, and a separate frozen MobileNetV2 encoder with fitted heads raises component classification from 10/148 to 15/148. The mask gain is concentrated in Prospect examples; with equal source-group weighting the simple template still wins. Both remain research models for supplied crops; paths, full-page discovery, dimensions and complete buildings are unfinished.

The [fine component boundary stage](docs/planning-component-footprints.md) recovers individual source faces around visible container labels using short source segments that coarse discovery omits. Original-page overlays distinguish these hypotheses from accepted physical building exteriors; heights, map alignment and path boundaries remain unfinished.

The [source-label outline stage](docs/planning-outline-semantics.md) links visible building/path/plaza role nouns to unique closed source enclosures, exposes shared-component and conflicting claims, and highlights supported associations on the original drawings. Physical identity remains unverified.

The [planning outline recovery](docs/planning-outline-recovery.md) retains unclassified closed source outlines and extracts bounded caption-view geometry with nominal paper-scale measurements and original-page overlays. Physical identity and geographic placement remain unresolved.

The [planning document collector](docs/planning-collection.md) follows unread
planning links in automatic bounded batches, retries temporary failures and
resumes verified saved progress without repeating completed PDF analysis.

The [automatic web planning pilot](docs/web-planning-pilot.md) passes discovered
original PDFs directly into drawing analysis, with page-specific role hints,
separate existing/proposed claims and a source review pack.

The [Web research tab](docs/web-research.md) gathers public source pages and PDF
text with citations and persistent cached evidence. An optional installed local
model can choose discovered links; website claims remain unverified observations.

The [original-drawing planning pilot](docs/planning-area-pilot.md) runs building
view and paving-candidate discovery together, with a source review pack and
explicit reconstruction blockers. A six-drawing Alton Woodcutters application
manifest is included; original PDFs and checked reference geometry are separate.

The [Windows desktop application](docs/windows-desktop-learning.md) runs world
jobs in isolated background workers, remembers evidence and failures locally,
and trains a small neural candidate ranker from independently reviewed feedback.
Its default managed-process memory limit is 16 GB (16,384 MB), with no GPU
required. Lower budgets remain available in Settings; leave RAM for the OS
and other applications. Windows builds package the
runtime into `VoxelMapperV3.exe`; optional local-model reasoning is separate.
Choose **Generate an area** to run the included real Alton pilot without editing JSON.
Use **Review and accuracy** to compare source PDFs with local geometry, save
correction drafts, regenerate supported edits into new native previews, explicitly import reviewed decisions and measure reconstruction
errors. The [visual review guide](docs/desktop-visual-review.md) covers the real
retained Wicker review and offline synthetic demonstration. Retained-study
checkpoints are separate research models; autonomous real-building reconstruction
has not passed a complete benchmark.
The [desktop area guide](docs/desktop-area-pilots.md) covers the Wicker building/plaza
studies, original-PDF recovery, cached evidence and bundled OCR/PDF helpers.
Full park autonomy and a trained general drawing/geometry model remain unfinished.

## Small-area world prototype

Run `python -m voxel_mapper.world_pilot --job examples/alton-world-pilot-job.json --output output/alton-world-pilot`
to generate an offline draft Bedrock world from retained Alton terrain and mapped
paths/roads. The [pilot guide](docs/world-pilot.md) explains input checksums,
planning readiness decisions and replay. Pending planning components stay in the
report; this example adds no verified planning building or ride geometry.

The additional `examples/alton-world-pilot-ostn15-job.json` pins an exact regional
OSTN15 grid for explicit terrain placement. Pilot exports also include a
source-boundary/saved-material comparison overlay; independent planning controls
and detailed structure acceptance remain separate requirements.

The opt-in [provisional Wicker component review](docs/provisional-component-review.md)
places an existing study mesh on dated terrain and mapped paths in two separate
orientation scenes. These worlds retain explicit estimated placement and zero
accepted planning components; originals and study evidence must be restored first.
The additional `examples/wicker-access-review-a-job.json` and `-b-job.json` add
an explicitly estimated half-step approach. Saved-world access audits check
headroom, interior connectivity and a grounded spawn, and retain unresolved doors
in `access-review.json` with a standalone plan/profile diagram.
The [connected doorway review](docs/connected-doorway-review.md) fixes the angled
narrow-opening cut and checks a separate exterior approach for every entrance.
Its additional jobs retain explicit native width approximations and zero
accepted planning components.
The [placement evidence replay fix](docs/registration-evidence-replay.md)
recomputes control/checkpoint fits before applying a saved registration. A real
retained-source job records the missing independent evidence and withholds
placement; stale accepted flags cannot authorize a changed transform.
The [native world walkthrough](docs/native-world-walkthrough.md) traces complete
spawn-to-interior routes through each entrance, rejects interior detours and
writes native waypoints plus a world-bound blank gameplay result form.
In-game playtesting remains pending.
The [buffered site context](docs/buffered-site-context.md) expands the pilot to
192 × 192 m with a fixed local origin, retained EA terrain, additional mapped
surfaces and estimated woodland proxies outside the original core.
The [whole-area navigation jobs](docs/whole-area-navigation.md) audit that complete
scene, distinguish continuous walking surfaces from terrain detours and retain
unresolved steps, disconnected components and rejected bridge candidates.
The opt-in [estimated path slab joins](docs/estimated-path-step-joins.md) add
source-linked half steps without replacing original blocks. Native checks retain
remaining steep sections and a separate pending gameplay result form.
The opt-in [planning plaza and paving review](docs/planning-paving-review.md)
recovers 40 source-linked footprints, including all three labelled plazas, from
the retained proposed site plan. Both review worlds retain terrain levels and
separate walking-surface routes from routes that need other surfaces.
The [planning paving joins](docs/planning-paving-joins.md) add bounded estimated
half steps on those footprints. All three plazas then have walking-surface
access in both orientations, with separate plaza-to-entrance results and
unapplied proposed level annotations.

The [Forbidden Valley scale trial](docs/forbidden-valley-scale-trial.md) runs
real retained terrain and mapped geometry at 32 × 32, 64 × 64 and 100 × 100
chunks. All three saved worlds pass complete native readback, nested-area and
terrain-boundary checks; the largest covers 1.6 × 1.6 km. A checkpoint/restart
trial and measured export memory/time are retained separately from gameplay
and planning acceptance.

## Whole-park batch jobs

The [automatic pitched-roof review](docs/automatic-gable-roof.md) combines
original roof-plan lines and long-elevation panel heights into a provisional 3D
main roof, with separate gable checks and an offline OBJ download. The adjacent
wing and physical identity/placement remain unresolved.

The [automatic wall and roof profiles](docs/automatic-facade-profile.md) recover
the main NW façade’s source-cell silhouette and uneven ground interface, with
separate raster thresholds and an interactive source comparison. Meshes retain
raster gaps and unresolved physical roles; adjacent gable/wing association and
roof depth/pitch remain separate work.

The [automatic unplaced façade preview](docs/automatic-facade-preview.md) now
checks Shop annotations against the fixed non-Shop layout and produces an
orbitable NW source context with seven overlapping opening outlines. Original
jamb bounds and a separately detected base band remain visible; physical wall,
aperture and placement roles are unresolved.

The opt-in [automatic drawing views](docs/automatic-drawing-views.md) prepares
source-linked view crops and nominal local geometry without per-view rectangles.
It retains original glyph evidence, whole-object membership and unresolved
scale/scope claims before physical assembly or alignment.

The optional [view component inventory](docs/automatic-view-components.md) then
discovers closed source regions, wall-band evidence and native/raster opening
alternatives without manual wing seeds. Original boundary and threshold proofs
remain available; physical outline and aperture selection stay unresolved.

[Drawing stroke context](docs/drawing-stroke-context.md) adds original-glyph links
and bounded residual searches around repeated-stroke ambiguity, preserving the
original scans and every excluded source group.

[Exact jamb work partitions](docs/partitioned-jamb-discovery.md) handle dense
independent stroke groups while preserving every eligible pairing and the
existing active-group, pair and work caps.

[Automatic plan opening links](docs/automatic-plan-opening-links.md) recover
original facing-endcap gaps inside floor-plan views and retain all compatible
nominal-width alternatives in the elevation residual scans. These links expose
cross-view ambiguity before facade alignment or physical opening selection.

[Automatic building and facade scope](docs/automatic-building-facade-scope.md)
uses visible building labels, exact source enclosures and numbered reference
rays to narrow those links, retaining original boundaries and unresolved facade
origins without manual building boxes or opening traces.

[Automatic elevation level context](docs/automatic-elevation-level-context.md)
binds original printed markers to whole automatic views and records every
threshold witness's jamb support above the printed level, preserving source
extents and unresolved physical floor/opening roles.

[Automatic facade alignment review](docs/automatic-facade-alignment.md) compares
independent plan and elevation extents before testing positions. Wicker's nearby
plan paint spans 14.111 nominal metres versus a surrounding elevation frame's
15.830 metres; the whole labelled enclosure spans 18.763 metres. Both comparisons
fail, so no origin is fitted to the opening and the discrepancy remains explicit.

[Automatic sheet-scale evidence](docs/automatic-sheet-scale-evidence.md) discovers
shared peripheral text and assigns fit/holdout roles before fitting. Wicker's
independent page-layout relation narrows the nearby-paint discrepancy to 0.305 m,
which still fails the 0.25 m gate. Artwork scale and corresponding physical corners
remain unverified; raw geometry and the original width rejections are preserved.

[Automatic wall-return corners](docs/automatic-wall-return-corners.md) now trace
original paint-side vertices and adjacent edge support. Wicker's marker-facing
corner diagnostic spans 15.837 m against the elevation's 15.830 m; six overlapping
opening alternatives agree in the forward direction, with the opposite side and
reverse results retained. The correspondence remains conditional on physical
corner roles and artwork-scale application; no source geometry is repaired.

[Automatic door-symbol evidence](docs/automatic-door-symbol-evidence.md) recovers
original short leaf/swing segments with exact source connectivity. Seven of
Wicker's 24 plan gaps have symbol candidates; one supports the six overlapping
NW position alternatives. The original illustrative-layout wording is retained.
Physical aperture identity and artwork-scale application still require evidence.

[Independent artwork controls](docs/automatic-artwork-scale-controls.md) now test
the layout relation with five visible non-Shop references: two fit controls and
three holdouts. The maximum held-out error is 0.0721 PDF points. The independent
NW corner span is 15.8347 nominal m versus the elevation's 15.8298 m. All target
spans remain outside the control hull, so physical scale/application stays unverified.

The opt-in [evidence-directed acquisition](docs/evidence-directed-acquisition.md)
bootstraps known planning drawings from an empty corpus, follows missing-evidence
requirements, and refreshes extraction after bounded downloads. Attempt receipts
prevent unchanged failed requests from repeating on restart; source matches do
not authorize physical geometry.

The [park job runner](docs/park-batch.md) collects planning PDFs, inventories pages,
normalizes source-linked geometry feeds, and reconstructs/export chunks through a
resumable disk-backed job. The compiler has been exercised with 150,000 synthetic
features. PDF semantic classification and registration remain separate evidence
stages; raw vector counts are not counts of physical park objects.

## Wicker Man planning generation test

Run `python -m voxel_mapper.wickerman --output wicker-man-test` after installing
`.[planning]`. This automatically acquires a bounded Wicker Man area at Alton
Towers and selects SW8 applications **SMD/2016/0315** and **SMD/2017/0111**.
The Alton Actions test uses this command and retains its artifacts even on failure.

The route association stage joins track ways by endpoint node identity, retaining
covered-way metadata and preserving crossings as distinct route positions.
On the recovered SW8 data, the closed six-way route is 779.21 m long. Fourteen
height labels now bind to their adjacent drawing crosshairs; ten have a single
provisional section match, while four crossing branches are explicitly reviewed
for this drawing (HP2, LP5, HP5, HP7). This remains a provisional height profile.
A painted tunnel outline is recovered using PDF implicit fill closure while
text masks and open strokes are rejected. Its printed-scale dimensions are
approximately 3.06 m by 19.60 m; height remains unknown.

Verified `sound_tunnel` adapter records can now supply a polygon, explicit
portal-to-portal centerline, absolute base/top elevation and a supported
`flat_rectangular` section with floor/roof/wall thickness and clear height.
The renderer emits a hollow shell and explicit interior air so overlapping
generic terrain/buildings do not fill the tunnel. Missing dimensions or
unsupported arches are withheld. An explicit `dark_stained_timber` structural
material uses an approximate dark oak plank palette. This renderer is tested
in a fixture world; the actual SW8 candidate remains unverified and unrendered.

The acceptance report checks ride layout, elevations, sound tunnels/screens,
widths, materials, paths/plazas/boardwalks, walls, fences, buildings and theming.
The Wicker Man inspector also scans up to 64 native-text report pages, retaining
up to 12 relevant later pages. This recovers the LVIA page 23 specification for
dark-stained timber ride structures/tunnels/screens and a maximum track level
of 201 m AOD. AOD is retained as printed; its realization is not assumed.

The automatic registration check fits similarity candidates from the named shop
footprint, checks the printed scale bar, and resolves orientation against mapped
track and distinct high/low labels. Repeated legend labels are excluded only
when one occurrence is near the track and alternatives are distant. Real SW8
evidence gives 14 near-track labels and one excluded legend label. Outputs remain
an alignment hypothesis: a shop is one object, and OSM may share the drawing
source. No independent survey controls, verified vertical datum, physical
geometry additions or as-built authority are inferred.

Drawing inspection retains up to 16 pages per drawing set instead of silently
stopping after page two. Report scanning also selects paths, walls, fences,
materials and drawing schedules, with ride-height specifications prioritized.
The SW8 Section 73 path application is classified as a report. Its scoped
pavement-block proposal, one-metre Deer Park Wall setback and 1:3 grading are
retained as proposed specifications; no stone type, colour or as-built polygon
is inferred from that wording. Every document reports omitted page count.

Paving extraction now resolves straight filled PDF subpaths and even-odd holes,
intersects explicit clip geometry, and associates polygons with a unique adjacent
filled legend swatch. Optional layers, unsupported groups/curves and ambiguous
swatches are withheld. Text knockout masks and duplicate polygons are excluded.
The recovered SW8 plan yields 17 existing-paving polygons, including one labelled
plaza. The proposed-paving extractor also reads original PDF tiling-pattern paint
operations and fingerprints their image bytes, palette and tile definition against
the unique `New Paving with levels` legend swatch. This recovers 18 proposed paving
footprints, including the approximately 279 m² labelled entrance plaza. It preserves
even-odd holes and graphics clips, and flattens cubic footprint curves to a bounded
0.2 PDF-point tolerance. Matching `/Im0` operators alone never identifies a pattern.
Unsupported/invalid paths remain withheld. The surface GeoJSON uses
the provisional alignment and is candidate evidence, not accepted world geometry.
Legend colours do not establish paving materials or Minecraft palette colours.

The dated-survey acquisition no longer excludes 2022 and earlier survey pairs.
For the Wicker Man test, the 5 January 2022 SK0540 survey (P_10682) was acquired
as matched one-metre DTM/DSM and cropped raw point-cloud evidence. The crop has
100% finite terrain coverage and 97.16% surface coverage; 176,384 raw returns
were retained. A survey-evidence stage samples ground and observed surface along
the mapped route at two-metre intervals, retaining missing values and source
identity. Its 391 positions span ground levels 177.68–192.24 m ODN. DSM values
are never rail elevations: trees, roofs and supports can occupy those positions.
No track-height verification or planning geometry is inferred from this stage.

For a visible prototype from retained acquisition inputs, run
`python -m voxel_mapper.wickerman --source-output SOURCE --output NEW_OUTPUT --estimated-reconstruction`.
This opt-in stage emits rails, timber ties, simplified bents and provisional
paving. It assumes printed plan levels are ODN. Height anchors now use the
actual circle/crosshair symbols beside the labels, rather than text centres.
All fourteen printed levels are retained: four crossing branches have
drawing-specific reviewed station windows, with alternative matches preserved
and no as-built verification claimed. Segment fractions transfer the controls
from BNG into the export CRS without mixing metre stations between projections.
Periodic cubic spans preserve every printed control, join smoothly with zero
slope at high/low marks, and cannot overshoot. Intermediate heights and
widths/support spacing remain estimates; ground is never substituted for rails.
Proposed paving is now emitted with an approximate stone-brick palette and takes
precedence over overlapping old preview paving. This does not establish as-built
layout, exact paving materials or planned pavement heights; ground samples still
place the preview pavement surfaces.
Air clearance is composed explicitly, and each reconstruction block is
checked after reopening the world. The player spawns on the recovered proposed entrance plaza when available.
Some interpolated sections intersect terrain; tunnel shells, effigy, fences and
detailed building interiors remain absent. This prototype is not an as-built model and
does not pass the verified planning gate; exit code 2 remains expected.

The station-to-lift gap has dedicated preview phases rather than one rising
interpolation span. The mapped station relation's three closed footprints produce
hollow timber shells with platforms, track passages and approximate flat roofs
from median dated DSM observations. Named station/maintenance FFL labels (183.25 m)
remain floor evidence: station rails are separately assumed 1 m below the floor,
and the lift foot 2 m below those rails. A level maintenance/station section is
followed by a descending exit before the mapped lift diagonal. The lift has two
inclines, smooth short gradient transitions, a centre chain marker and side walkway.
Construction observations document the right-turn station exit and a gradient
change about one third of the way up; the exact break position, rise allocation
(60% in the lower incline), rail offsets and roof forms are still estimates.
Every assumption is retained in `estimated_reconstruction.station_lift`; none
can pass verified planning acceptance. Station platform coordinates are retained for visiting; spawn uses the proposed entrance plaza when recovered. Export verification also requires every plaza paving block to have two air blocks overhead and a continuous paved route to existing paving at least 20 m from spawn, using four-neighbour cells and at most one-block height steps.
References: [July 2017 construction observations](https://www.towerstimes.co.uk/news/2017/07/06/mi7-returns-mid-season-update-featuring-sw8/)
and [March 2018 opening observations](https://www.towerstimes.co.uk/news/2018/03/09/wicker-man-meet-the-maker-at-alton-towers-resort/).

PDF annotations retain their drawing positions; complete bounded vector evidence
retains curves, clipping/group records and styles in compressed drawing-space
files. These candidates do not imply georeferenced or as-built components.
The current Alton adapter supplies zero physical planning records: the world is
therefore explicitly a **baseline**, and the test exits 2 for missing planning
geometry rather than passing because terrain export succeeded.

`--planning-cache` reuses hash-checked recovered official PDFs and automatically
fetches missing official attachments. Cached sheets are inspected first; missing
sections/elevations and floor plans precede other missing documents, with proposed
revisions prioritized. After three consecutive download failures, remaining live
attachments are explicitly deferred while cached evidence stays usable. Downloaded
PDFs are retained with their observed checksum; missing geometry is never promoted
by this recovery step. For a local rerun,
`--source-output` reuses an existing Alton acquisition's input, source metadata
and rasters; it creates a fresh baseline and does not import old planning records.
The source acquisition may have failed at a larger-area export while still
containing usable acquired rasters. Neither option invents coordinates or heights.

# Voxel Mapper V3.1

Raster grid inspection now tests actual thin orthogonal crosshairs near coordinate-label intersections, within a twelve-pixel correspondence window. Both continuous, nearly symmetric strokes must be present; incomplete strokes, thick shapes and ambiguous nearby symbols are withheld. At least four noncollinear complete marks must support a stable affine drawing-coordinate fit and held-out-mark checks. The Thorpe scan supplies six complete symbols with a maximum held-out residual of about 0.029 drawing coordinate units. This is internal consistency, not surveyed geographic accuracy: OCR/mark identity, CRS, coordinate units and constant offsets remain unverified. Consultation inspection exports only counts/status/residuals; controls and transforms require explicit reuse permission and never insert world geometry by themselves.

When border coordinates remain sparse, scan inspection now retries up to four coordinate-shaped words directly from their original PDF regions at 300 dpi. A baseline border pass proposes small regions; its ambiguous characters never become accepted coordinates. Region rendering is limited to 1024 pixels per side, one million pixels and 4 MB; region OCR is limited to 100 KB, with a 75-second shared retry deadline and shorter per-process deadlines. Only one exact axis-labelled coordinate above the unchanged confidence threshold can be recovered from a crop. Rotated pages/non-default UserUnit do not use this pathway. This improves legibility without digit substitutions, full-page high-resolution rendering or geographic-registration claims.

Scanned pages now receive four targeted border OCR passes, including quarter-turn rotation and 3× enlargement for small vertical coordinate labels. Each pass has an 8-million-pixel / 8 MB TSV / ten-second budget. Exact six-digit `E`/`N` labels above confidence 70 are checked in the corresponding border orientation; digit substitutions and unlabeled numbers are not repaired. Crop/rotation positions are inverted back into page pixels. Three distinct coordinates per axis are required for held-out spacing checks; duplicate labels on opposite borders add no independent controls. Inconsistent spacing, reversed axes and conflicting duplicates are withheld. Reports contain counts/residuals without coordinates or transforms: even consistent OCR label centres do not establish surveyed intersections, CRS or geographic registration. TSV parsing now explicitly disables quoting, preventing printed quotation marks from merging unrelated OCR rows.

Scanned drawing inspection now renders text-poor nonempty PDF pages temporarily with Poppler and runs English Tesseract OCR. At most two pages per document are processed, each within 4096 pixels per side, 40 MB image / 8 MB TSV / 20,000-word limits and separate 30/45-second process deadlines. Lines containing words below confidence 70 are withheld as a whole. Material/labelled-level, printed-scale and explicit-EPSG candidates are recorded with OCR provenance; no raw text or scans are packaged and no coordinates, polygons, materials or heights are assigned to world features. Rectilinear `/RL` viewport measurements are identified as scale-only, never geographic registration. The map/test Actions workflows install the inspection executables automatically; missing tools and budget failures remain explicit.

Council acquisition now reads related permission references from each result row's named development-description cell. Mentioned permissions are checked before material-related applications and other recent filings, within the existing ten-application budget. This avoids dropping original drawing packages simply because newer discharge/variation applications are listed. Candidate links and uninspected references are recorded; ambiguous rows and unrelated page text are ignored. The PDF inspection round-robin prefers physical site/floor/platform/landscape plans and land surveys over location/block/application sheets and comments. A proposal mention remains unverified context, and this discovery change does not itself produce planning geometry or repair the current world.

The automatic dated-terrain pipeline now acquires the uniquely advertised matching National LIDAR point cloud. Survey/date/tile filenames, declared British National Grid coordinates, ODN source metadata, native scales and crop extent are checked; the actual EA WKT's scale-factor rounding is accepted only with matching EPSG/base-CRS identities and all other projection parameters. Downloads use a 2 GB disk budget, decode in 500,000-point chunks, scan at most 150 million points and retain at most 15 million crop points. Crop XYZ, classifications and source hashes are retained. Point-cloud ground classification never substitutes for final DTM, submerged beds or floor levels.

Generation adds observed class-6 building surface voxels only inside exactly one accepted building footprint, excluding withheld/synthetic returns, missing ground references and implausible relative heights. At least two observed returns must support each metre voxel. Materials are generic, isolated cells are omitted, and no mesh, unseen wall/floor, volume or gap is interpolated. Classified surfaces supplement the existing profiles; classification and footprint/survey epoch alignment remain unverified. The live 2023 Thorpe archive contains 144,142,470 points; its bounded park crop retains 4,407,516. The initial surface audit retains 24,158 building voxels, including 2,454 for the Dome, 479 of which were absent from its preceding roof-only output. These are partial observations, not complete Dome geometry.

Accepted planning paving components with a recognized constituent material now override overlapping OSM paving at the same block, regardless of input order. Their holes leave the underlying mapped surface intact, and buildings/structures/roofs retain their higher physical-layer priority. Unspecified materials and generic `paved`/`unpaved` classes receive no drawing override. Adapter declarations still require reuse, registration and as-built gates; this composition fix does not acquire missing Thorpe drawings or prove their accuracy.

Automatic EA multibeam bathymetry discovery is now connected to generation when terrain uses ODN. The official half-metre EPSG:27700 index supplies candidate archives, not proof of lake coverage. Up to four newest matching archives are checked with bounded downloads/expansion/crops; only finite native measured bed elevations produce a bathymetry raster. Nodata is preserved, with no depth interpolation, constant-depth fallback or water-body mean-depth substitution. The first usable archive is selected; cross-archive mosaics are not yet supported and coverage can be partial. Selected surveys, hashes, coverage and failures are retained. A fresh live Thorpe check timed out; the previously acquired official index has no tiles intersecting the exact current bounds, so this change does not claim measured Thorpe beds.

Water profiles separately report surface elevation/method, derived depth range, unknown-depth column count and measured-bed coverage status. Depths derived from measured beds still use unverified declared or terrain-estimated water levels; they are not surveyed depths. Surface elevation must never be interpreted as depth. Explicit mapped pedestrian areas (`area:highway=pedestrian` or `highway=pedestrian` with `area=yes`) are classified as plaza polygons and retain tagged material palettes. Open plaza boundaries are withheld, not buffered into guessed paving. Missing paving materials and the lack of usable automatic planning geometry remain unresolved.

England acquisition now first discovers the newest advertised matched one-metre National LIDAR DTM/last-return DSM pair, including 2022 and earlier dated surveys. A bounded single-tile pair is accepted only when archive filenames identify the same survey and dates, both grids match in EPSG:27700, and terrain has at least 99% finite coverage of the requested crop. Surface nodata is preserved and existing building/bridge coverage checks still apply. Native metre crops retain survey dates, coverage fractions and archive hashes; OSTN15 must be available for the best metre-scale transformation. Incomplete catalogues, ambiguous tile pairs, mismatched surveys, unsupported rasters, download limits and insufficient terrain coverage retain the existing composite/global fallback with recorded reasons. A newer survey does not establish present-day or independently surveyed accuracy, and airborne water samples are still not bathymetry.

When a dated pair is selected, the composite DSM is also acquired as an optional per-building fallback. The preferred profile must fail before the whole older profile is tested with the same coverage/plausibility gates and the remaining shared sampling budget. Surfaces are not blended or interpolated; chosen roof/elevation source IDs and the failed preferred attempt are retained. Elevated buildings still produce roof-only geometry. Fallback survey epochs may differ from current terrain/OSM and remain explicitly unverified. Bridge candidates continue using the preferred pair.

Automatically acquire public geographic data and generate a **Minecraft Bedrock `.mcworld` at one block per metre**. Start with a park name/address or bounding box. The normal workflow needs no uploaded terrain, manually prepared GeoJSON, dataset URLs or Minecraft world template.

**Scale and accuracy are different.** Export preserves metric scale and terrain relief, but available public evidence limits reconstruction detail. Current worlds are labelled draft/unverified: building extrusions or DSM-derived roof profiles and mapped paths do not establish themed facades, interiors, or 3D coaster tracks.

## Run on GitHub Actions

### Measured beds and planning components

Permitted registered PDF vectors now retain paint-group identities. A polygon stage reconstructs explicit even-odd fills (`f*`, `B*`, `b*`) using their fill topology, preserving holes and islands while keeping independent paints and viewports separate. Groups with an omitted/out-of-domain boundary are withheld in full. Invalid rings and resource exhaustion produce no partial topology. Nonzero-winding fills, strokes, curves and complex rendering remain unsupported by this stage. Outputs are unclassified, unplaced candidates, not verified plaza/path/ride geometry. Runnymede's reuse gate remains closed and cannot produce polygons through this stage.

Native PDF text origins can now produce bounded semantic association candidates for permitted registered polygons. Single-line feature labels, materials/colours and labelled elevations are retained when the origin falls strictly inside exactly one polygon in the same viewport and CRS. Holes, boundaries, overlapping polygons and multiline fragments are withheld; there is no nearest-feature guessing or cross-page matching. Text origins are not reliable text extents or leader-line targets, so containment remains an unverified hypothesis and does not select a material, establish a floor height or insert world geometry. Runnymede inspection reports this stage as reuse-blocked.

Ordinary PDFs with one explicit projected metre EPSG declaration and four to 64 single-line `E: <value>; N: <value>` labels can produce candidate registration from native text origins, subject to reuse permission. Available non-ballpark coordinate transformations must declare at most one metre accuracy; the affine fit uses residual and leave-one-out checks and forbids extrapolation outside the control hull. This does not locate grid intersections or verify survey marks: constant label offsets can pass every consistency check. Missing/conflicting CRS declarations, geographic/non-metre CRSs, unstable controls, wrong-area fits and resource exhaustion are rejected. Embedded GeoPDF registration is not overridden, Runnymede stays reuse-blocked, and no world geometry is added.

An optional `require_marks=True` mode instead uses centred short orthogonal stroke crosshairs with a unique explicit straight leader attached to each E/N label origin. Missing or ambiguous leader attachments reject the registration; there is no nearest-mark or text-origin fallback. Native graphics transformations are respected; unsupported rendering is withheld. Crosshairs are candidate survey symbols, not verified survey marks. General coordinate-grid intersections, curved leaders and raster/OCR drawings remain unsupported. Council inspection reports this mode behind its reuse gate.

`check_external_controls` audits three to 64 separately supplied check points in the exact registration metric CRS. Checks require source/evidence identifiers, explicit reference uncertainty and a withheld-from-fit declaration, and must span at least one quarter of the control hull area. Error plus reference uncertainty must stay within the specified tolerance (at most one metre). Agreement is an audit result, not independent certification: source independence, landmark identity and uncertainties are adapter declarations, and no automatic external control provider is connected. Reuse, revision and construction gates remain separate; neither mark detection nor check-point agreement adds world geometry.

`require_grid=True` supports an additional bounded native PDF case: individually labelled `E: <value>` and `N: <value>` straight grid strokes, with each label origin attached to exactly one unused stroke endpoint within one PDF point. At least two parallel lines per axis are required; actual stroke intersections (at most 64) supply the paired control points, with no line extrapolation, nearest-line selection or text-origin fallback. Content transformations are respected, conflicting attachments and unsupported rendering are rejected, and the existing declared-CRS, fit, area and control-hull checks apply. Labels and line identity remain unverified, so internal consistency does not establish surveyed accuracy. Unlabelled, split-stroke, curved and raster grids remain unsupported, and Runnymede is still reuse-blocked.

Council document discovery now also selects materials/finishes/paving schedules, topographic/bathymetric surveys and flood/drainage reports. A deterministic round-robin inspection order gives plans, elevations, materials, surveys and water reports a share of the existing PDF budget rather than spending it all on location plans. The budget remains bounded; omitted inspections are reported.

Temporary PDF text inspection extracts labelled floor/water/bed/ground/ridge/eaves level candidates, retaining numeric values, explicitly printed units and datum labels separately. AOD/mOD alone never establishes a specific datum, units are not invented, and scale/layer numbers are not elevations. Context-labelled material and colour candidates remain separate when specifications are mixed. Existing/proposed labels are recorded as unverified text. At most 100 candidates per page are retained, long lines/overflow are reported, and raw text/PDFs are not packaged. Candidates have no verified polygon association and never enter world generation by themselves. Automatic application discovery remains subject to provider coverage/access; this is not an automatic drawing-to-polygon implementation.

The build engine supports a separate `bathymetry` raster specification with `elevation_type: bed_elevation`, metre units, registered source ID and a declared vertical datum matching terrain. It emits one stone substrate block at each sampled bed elevation and a water column above it up to the estimated/mapped surface. Stone is a substrate approximation, not measured bed material. Missing, nonfinite, above-water, deeper-than-100 m or sub-voxel-depth samples retain surface-only output with counted warnings; no depth interpolation is performed. Airborne DTM is not automatically used as bathymetry. The automatic EA provider supplies this specification only when measured samples are acquired; no measured Thorpe coverage has been established.

Drawing adapters can supply `planning_geometry_records` to the build engine. Each component needs a unique ID, registered source, document/revision identity, verification reference, confirmed reuse permission, confirmed registration and confirmed as-built status. Supported semantic types are `plaza`, `path`, `ride_structure`, `building_component` and `building`. Registered WGS84 polygons/multipolygons preserve holes and must fit acquisition bounds. Structure components require finite `elevation.base_m` and `elevation.top_m` with the matching datum; PDF layer names/numbers never substitute for elevations. Multiple independently specified components can describe an elevated structure without filling the air underneath. Buildings in this pathway use explicit component elevations rather than mixing drawing geometry with unrelated DSM estimates.

Known drawing `surface` materials use the same Minecraft palette as mapped paths. Concrete additionally supports the sixteen named Minecraft colours via `surface_colour` / OSM `surface:colour`; unsupported colours keep the base material and a warning. Material and colour are Minecraft approximations, not an exact visual match. Adapter confirmations are required inputs, not independent verification performed by the voxelizer. Rejected components produce explicit report decisions. Automatic acquisition is wired to consume a council adapter's `geometry_records`, but the existing Runnymede adapter does not yet produce usable records: automatic PDF semantic interpretation/registration and a permitted drawing source remain outstanding. These engine capabilities do not change the downloadable Thorpe draft on their own.

Elevated OSM building footprints with positive layer tags can retain a DSM-derived roof surface when the existing coverage/plausibility checks pass. Only a one-block roof surface is emitted: the unknown elevated floor, walls and supports are left unmodelled. Negative layers and tunnels remain omitted without explicit elevation. This is a partial unverified roof model, not complete complex-building reconstruction.

Automatic polygon locations now acquire a 200 m context margin and build the resulting bounding box, including mapped lakes outside the leisure boundary. Explicit bounding boxes remain unchanged; all area and voxel budgets still apply. Lakes crossing the context bounds remain clipped, so this does not guarantee complete surrounding lake coverage.

Polygon water is represented by a single horizontal surface using an explicit datum-compatible elevation, or a median of at most 81 interior terrain samples when their central elevation range is within 1 m. Raster estimates are unverified, and inconsistent or insufficient samples cause omission with a reported error. Airborne terrain over water is not bathymetry: grass terrain is suppressed inside mapped lake polygons, and no measured lakebed or depth is claimed. River centerlines still use the existing extrusion model.

Path materials use mapped `surface` tags, including asphalt, concrete, paving stones, brick, cobblestone, wood, metal, stone and unpaved surfaces. Minecraft blocks approximate the real material. Missing or mixed material tags retain an explicit fallback warning; `paved`/`unpaved` identifies a class rather than a known constituent material. Planning drawings do not yet supply material specifications or constructed polygons automatically.

Open **Actions → Voxel Mapper 3.1 — Bedrock World → Run workflow**:

- `location`: a specific park name and country/address, such as `Thorpe Park, Chertsey, United Kingdom`.
- `bbox`: optional `west,south,east,north`; overrides the location name. Maximum bounding area is 4 km² per run.
- `strict`: fail the accuracy gate after generating and retaining the draft world if evidence warnings remain.

Download the workflow artifact. Open `park.mcworld` in Minecraft Bedrock to import it. Inspect `quality-report.json` for omitted features, assumed dimensions, terrain coverage and reconstruction limits. `acquisition.json` records provider outcomes. Ambiguous names fail rather than selecting a park silently.

The workflow is manually dispatched, but every supported data acquisition and export step inside it is automatic. Larger regions currently need separate bounding-box runs; seamless tile stitching is future work. This pipeline targets Bedrock 1.21.130 data through pinned Amulet Core; an actual in-game import still needs validation.

## Automatic sources

| Data | Acquisition and evidence handling |
| --- | --- |
| Park location/boundary | Nominatim; polygon boundaries are used when available |
| Buildings, roads, footways, parking, water | OpenStreetMap/Overpass with retained raw response and source attribution |
| England terrain | Environment Agency native 1 m DTM WCS, with coverage discovered from capabilities |
| England building surfaces | Automatic last-return 1 m DSM acquisition when compatible EA ground elevations are available |
| Other regions / unavailable EA data | Automatic Open Topo Data Mapzen sampling; coarse mixed-source fallback is flagged |
| England planning evidence | Automatic spatial queries for planning authorities, applications and listed-building records; coverage and document-catalogue availability reported |
| Supplemental buildings | Automatic Overture release discovery and bounded footprint download; disjoint non-OSM source footprints supplement existing mapped features |
| Runnymede drawings | Automatic application-address search and document lists from discovered references; bounded temporary PDF inspection, with blocked searches and reuse restrictions reported |
| Bedrock world | Automatic LevelDB world creation, block composition, read-back validation and `.mcworld` packaging |

Mapzen's approximately 30 m output includes areas derived from lower-resolution data. It does not supply one-metre surveyed accuracy. Provider outages cause failure, or a documented supported fallback; no fabricated terrain is substituted. All extracted raster/input evidence is retained alongside reports. Data provider API limits are respected for the elevation service (100 samples/request and at least one second between requests).

OSM multipolygons preserve courtyard holes. Incomplete relations are reported. Missing widths/heights are reported as assumptions; draft buildings default to 6 m. Ground features follow per-column sampled terrain. Bridges, tunnels and nonzero layers without absolute elevation evidence are omitted with errors; OSM layer numbers never become guessed heights. Their elevations are not currently acquired from another automatic source.

Verified planning-drawing geometry extraction, independent surveyed control-point validation, classified building meshes and 3D ride geometry are **not implemented**. Planning record discovery and spatial context matching are implemented for the England national API. A Runnymede adapter supports address search, document listing and temporary PDF inspection; incomplete/blocked coverage is explicitly reported. Capability gaps are included in every report, so strict mode cannot certify a complete accurate park with the current adapters. There is no manual data preparation step hidden behind these capabilities.

## World export

- One voxel maps to one Bedrock block; exports reject other voxel sizes.
- East is Minecraft positive X; north is negative Z. Local projection details are recorded.
- A constant Y offset places the lowest mapped elevation at Y=64 while preserving relative heights. Geographic elevation equals Minecraft Y minus the recorded offset.
- Areas exceeding the supported vertical range fail instead of being resized or cropped.
- Measured dry-land terrain columns extend to one shared artificial foundation, 16 blocks below the lowest dry-land sample by default. This closes hanging hillside shells without changing surface elevations. Water and elevated roofs never create foundation columns; the foundation is a rendering support, not measured geology or bathymetry. The composed-block budget still applies.
- Generic block materials represent feature classes; accepted DSM building profiles use distinct wall and roof blocks. Overlap is composed deterministically: structures/buildings take precedence over paths, parking, water and terrain.
- Chunk writes are processed one at a time using an on-disk composition database. Every composed block and every unwritten air cell in saved sections is checked after reopening the Bedrock world before packaging. Palette index zero is explicitly reserved for air to prevent solid blocks filling otherwise empty sections.
- The world name marks it as a draft, and attribution/georeferencing files are included in the `.mcworld`.
- Minecraft can generate unrelated terrain beyond exported chunks; the mapped area is recorded in the configuration.

The voxel budget, scan budget, native raster budget and world block budget bound resource use. The world is structurally verified using Amulet, which is not equivalent to testing import and play inside Minecraft.

## Local execution

Python 3.12 is used in Actions. Native dependencies may require a C/C++ compiler.

```sh
CC=gcc CXX=g++ python -m pip install .
python -m voxel_mapper.cli --location 'Thorpe Park, Chertsey, United Kingdom' --output output
python -m voxel_mapper.cli --bbox=-0.5124,51.4027,-0.5116,51.4033 --output small-area
python -m unittest discover -s tests -v
```

Use an empty output directory per run to prevent stale exports being mistaken for successful new output. `--strict` retains the generated draft and fails if warnings/errors remain.

## Evidence and formats

`voxels.jsonl` retains feature/source identifiers before composition. `input.geojson` is WGS84; `features-local.geojson` uses the local projected CRS recorded in the report and is not RFC 7946 WGS84 GeoJSON. `resolved-config.json` records the automatically selected sources, location and bounds. GeoTIFF checksum, pixel spacing, horizontal CRS and declared vertical datum are reported. EA data uses ODN; fallback Mapzen heights are not asserted to share a verified survey datum. No automatic vertical datum transformation is applied.

Provider documentation:

- [Environment Agency DTM WCS](https://environment.data.gov.uk/spatialdata/lidar-composite-digital-terrain-model-dtm-1m/wcs)
- [Open Topo Data Mapzen data](https://www.opentopodata.org/datasets/mapzen/) and [API limits](https://www.opentopodata.org/)
- [OpenStreetMap attribution/licence](https://www.openstreetmap.org/copyright)
- [Nominatim usage policy](https://operations.osmfoundation.org/policies/nominatim/)
- [Amulet Core](https://github.com/Amulet-Team/Amulet-Core)

## Automatic building surface profiles

When EA terrain is selected, the pipeline automatically downloads the compatible last-return DSM without asking for files or URLs. Other regions currently retain the declared-height/estimated-extrusion fallback; the report records that no compatible surface provider is implemented there. Mixing the coarse Mapzen terrain with ODN surface data is prohibited.

Within mapped building polygons, ground and surface samples form a 2.5D model: vertical columns from one estimated foundation plane to observed surface elevations. This retains metre-grid roof slopes, ridge height changes, stepped profiles and courtyard holes. The default foundation plane uses the 10th percentile of available ground elevations inside the footprint; it is an estimate, not a surveyed foundation. Observed roof columns receive a roof block over the generic wall material.

Checks reject insufficient sample coverage (below 90%), implausible surface-minus-ground heights (outside 1.5–120 m), and strong conflicts with declared building height. Isolated returns more than 3 m above neighbouring samples are omitted. Rough surfaces can trigger rejection as possible vegetation or complex geometry. Missing/outlier columns in otherwise accepted profiles are left unmodelled and reported, rather than interpolated. Small footprints with fewer than four usable voxel columns fall back. Building sampling is capped at 200,000 bounding-grid checks per feature and shares the total scan budget.

Rejected surface profiles use the existing tagged/assumed-height fallback with the rejection reason retained. Accepted profiles retain DSM/DTM source IDs, height statistics, usable fraction, omitted/outlier counts, foundation method and uncertainty warnings in `building_profiles` within the quality report. All profile records remain `accepted_unverified`: a DSM includes vegetation and equipment, and the composite's observations span different dates. These checks do not classify every return or prove that a current footprint matches an old survey.

The automatically selected EA source metadata records its composite observation period (2000–2022). Newer construction may be missing; detailed decorations and overhanging/undercut geometry cannot be recovered from this surface grid. [EA DSM metadata](https://environment.data.gov.uk/dataset/9ba4d5ac-d596-445a-9056-dae3ddec0178) describes the source's last-return surfaces and observation period.

The EA adapter also downloads the open OSTN15 datum grid automatically, retains its checksum, and records the selected coordinate operation and its stated accuracy. If that download fails, the available fallback operation is recorded and the quality report flags degraded horizontal conversion. Operation accuracy does not certify OSM footprint accuracy or survey alignment.

## Automatic transport surfaces

Mapped roads, paths, sidewalks, queues, cycleways and steps retain separate feature classes. Closed `area:highway` polygons use their actual mapped footprint; ordinary closed centreline ways remain lines. Construction/proposed/abandoned/razed highways are omitted and reported. Sidewalk and queue geometry must be mapped explicitly; road tags alone do not establish their position.

Line widths use `width_m`, then OSM `width`, then `est_width`. Single positive metre, feet and feet/inches values are supported. Ambiguous lists/ranges and unsupported values are reported before trying another supported value or a documented class estimate. `maxwidth` is an access restriction and is never used as geometry. Defaults are 6 m for roads, 3 m for service roads/tracks, 2 m for paths/sidewalks/cycleways/steps and 1 m for queues. These are assumptions, not measured dimensions; sub-metre widths warn about voxel quantisation. Lane counts do not invent lane geometry.

Supported `surface` tags choose approximate Minecraft materials: asphalt, concrete, paving stones, cobbles, wood, gravel, compacted earth, dirt, grass and sand. Missing/unsupported surfaces use a generic class material with a warning. Paving occupies one block at the sampled ground elevation, including fractional raster elevations, rather than raising paths into two-block extrusions. Steps follow sampled terrain; individual tread dimensions are unknown. `transport_profiles` records class, width, width source, original surface, selected block material and assumptions. Each paving voxel retains its feature and elevation source IDs. Tagged widths/materials are evidence from OSM, not independently surveyed accuracy.

References: [OSM width](https://wiki.openstreetmap.org/wiki/Key:width), [surface](https://wiki.openstreetmap.org/wiki/Key:surface), [area:highway](https://wiki.openstreetmap.org/wiki/Key:area:highway).

## Automatic planning evidence and feature matching

Inside the England provider discovery window, every run queries the [Planning Data API](https://www.planning.data.gov.uk/docs) using the selected WGS84 bounding polygon. The adapter discovers intersecting local planning authorities, planning applications and listed-building records. It checks the planning-document catalogue automatically. No dataset URL or record upload is required. A separate Runnymede adapter handles that council's public portal; other council adapters and drawing georeferencing are not implemented. Regions outside the discovery window are explicitly `not_supported`; the window itself does not establish national coverage.

Raw query pages, checksums and the document catalogue are retained in `planning-evidence/`. `planning-discovery.json` records timestamps, counts, provider failures, empty results and pagination limits. Queries are bounded to five pages of 100 records per dataset; hitting the limit reports truncation. Outages are distinct from successful empty responses and do not silently claim complete coverage. Empty results do not establish that a site has no applications or buildings.

`planning-matches.json` records spatial candidates in a local metric CRS. Site polygons/record points are associated with intersecting mapped features; multiple candidates are explicitly ambiguous. Authorities are separate context. Original OSM geometry, heights and source IDs remain intact; `planning_evidence` references add record IDs, dates and links to candidate features. The matcher does not assert identity from proximity or turn a development-site boundary into a building footprint. Invalid/out-of-area evidence is rejected, courtyard holes are respected and candidate comparisons share a bounded budget.

Planning permission or an application date does not establish that a structure was built. All associations are context with construction status `not_verified`; the current adapter makes **zero physical additions or geometry replacements**. Confirmed as-built survey/drawing interpretation and stronger geometry conflict resolution require further adapters. Coverage status and matches appear in the packaged world quality report and Actions artifact, so the added records cannot be mistaken for increased measured world accuracy.

## Runnymede consultation drawings

When authority discovery identifies Runnymede (`E60000275`), the pipeline automatically searches its public portal using the resolved place name. Bounding-box runs use a unique named theme park from the raw OSM response when available. Search uses the public form's state and selected fields, carries the form/page referrer through navigation, and follows at most three results pages. Application references are prioritised by recent reference year/serial within the last century before the application budget is applied; this is not a construction-date or approval-status claim. Address matches are candidates, not surveyed spatial matches. A 403, outage or unrecognised page is reported as blocked/unavailable. The adapter can also use application references found in the national records; it never hardcodes a Thorpe Park application number or guesses document IDs.

For up to ten discovered applications, the adapter reads public document-list metadata, verifies the requested reference, keeps plan/drawing/survey entries and records their opaque IDs, titles, original received-date strings and URLs. Dates remain raw because portal date formatting can be ambiguous. At most 500 drawing records and six PDF inspections are processed per run; omitted/truncated counts remain visible in `council-drawings.json` and the world report. Original correspondence documents are excluded from the drawing inventory.

PDF inspection downloads at most 10 MB per document temporarily, validates PDF format and inspects up to twelve pages. It records checksums, page sizes, printed scale/revision/date candidates, and viewport/LGI registration results. Encrypted/invalid documents and budget failures are reported. Fonts used by planning PDFs are supported through fontTools. Text-poor nonempty pages receive bounded OCR label inspection as described above; scanned coordinate registration and polygon reconstruction remain unsupported. Printed scales are **not map registration**; no geometry is placed, no revision is assumed to be current/approved, and no construction is inferred.

The council's [copyright notice](https://www.runnymede.gov.uk/planning-permission/view-object-support-application-1) restricts downloaded drawings to consultation uses. The adapter records `consultation_only` reuse status and does not retain/redistribute original PDFs in the Actions artifact or world. Licenced geometry reuse, drawing vectorisation, control-point alignment and as-built verification remain outstanding. Public availability alone does not give a drawing the national planning dataset's OGL licence.

## Embedded GeoPDF registration checks

PDF inspection automatically validates ISO-style `/VP` viewports with `/GEO` measures containing explicit WGS84 EPSG:4326 coordinates. `/GPTS` is read as latitude/longitude and `/LPTS` as normalised viewport positions. EPSG/WKT declarations must agree. Other datums/projected systems, legacy LGI encoding, page rotation, non-default UserUnit and missing control arrays are currently unsupported rather than inferred.

Each viewport needs four to 64 unique controls, a valid page rectangle, a stable non-collinear fit, and a maximum local extent of 20 km. An affine transform maps normalised page positions into the build's local metre CRS. Both fitted residuals and withheld-point prediction errors must be at most 0.5 m. When build bounds are available, the registration must intersect them. Multiple/inset viewports retain separate candidates; none is selected automatically. At most sixteen viewports per page are inspected.

Successful registrations remain `internally_consistent_unverified`: embedded control agreement is not independent surveyed accuracy. Reports retain the transform, CRS, errors, controls' convex hull and any declared boundary restriction. The coordinate helper rejects points outside that domain to prevent extrapolation. Plain PDFs report `metadata_missing`, and rejected metadata retains a reason. These checks establish an auditable candidate coordinate mapping, **not drawing vectorisation, physical geometry, construction status or reuse permission**. No original PDF is added to the world.

References: [GDAL GeoPDF documentation](https://gdal.org/en/stable/drivers/raster/pdf.html), [ISO 32000-2 geospatial specification corrections](https://pdf-issues.pdfa.org/32000-2-2020/clause12.html).


## Reuse-gated vector boundary candidates

`drawing_vectors.extract_vectors` can extract straight, painted PDF subpaths for sources with established geometry reuse permission and validated GeoPDF registration. It applies nested content matrices and graphics-state restoration, handles line/rectangle/close operators, and retains fill boundaries separately without interpreting them as building footprints or resolving holes. Each viewport is a separate layer with its local metre CRS. Paths crossing the registered domain or page crop box are omitted rather than extrapolated.

The default reuse gate blocks extraction. Runnymede consultation inspection explicitly keeps this gate closed and reports `blocked_reuse`, with no derived coordinates retained. No automated permitted drawing provider is connected yet. This is an extractor capability tested with synthetic PDFs, not an additional source of park detail in the current workflow.

Curves, clipping, form/image XObjects, marked/optional content, external graphics states and unknown operators reject the entire page with a reason; partial geometry is discarded. Extraction is capped at 10 MB content, 100,000 operations, 2,000 painted subpaths, 20,000 constructed points and 64 graphics-state saves. Candidates remain unclassified and construction-unverified, and are never inserted into a Minecraft world. Semantic interpretation, independent alignment and a permitted source adapter remain required.

Reference: [ISO PDF graphics/path specification](https://udp.adobe.io/document-services/docs/assets/35e4369068f86065372c18787171a17e/PDF_ISO_32000-1.pdf).


## Automatic supplemental building footprints

Every location/bbox run queries the official Overture STAC catalog, pins its current release, and downloads bounded building records through `overturemaps` 1.0.2. An isolated Linux reader has a 180-second deadline, a 64 MB output ceiling and a 20,000-feature ceiling. The same 4 km² area budget applies. Interrupted, malformed or failed downloads are discarded completely, with explicit provider errors; an empty result is `empty_coverage_unknown`, not verified absence. Catalog/data hashes, UTC query time, release, source metadata and per-feature decisions remain in the Actions artifact and world quality report.

The building theme is ODbL. The world credits Overture and upstream contributors and links the [building attribution list](https://docs.overturemaps.org/attribution/#buildings). Full upstream source records are retained on each accepted feature. See the [official building guide](https://docs.overturemaps.org/guides/buildings/) and [official Python client](https://docs.overturemaps.org/getting-data/overturemaps-py/).

OSM-derived geometry is withheld, including buildings absent from the current OSM response: an older Overture release cannot silently reintroduce deleted OSM buildings. Additional geometry needs a traceable non-OSM source (upstream record ID or provider/resource/version tied to the retained GERS ID and release), a valid ground-level 2D polygon, 2–100,000 m² area, and at least 0.9 confidence when its source supplies confidence. Underground/elevated records and unsupported heights are rejected. Candidates within 2 m of any mapped feature or an accepted supplemental building are withheld; footprints are never cut into fragments to make them fit. Existing geometry and attributes remain unchanged, and a shared 100,000-check budget bounds conflict resolution.

Accepted supplemental footprints enter normal building generation, including the existing DSM roof checks when compatible data is available. Supplied height is in metres; otherwise the same documented fallback applies. Footprints can be imagery-derived roofprints and do not establish recent construction status or surveyed accuracy. Building parts, independent validation and detailed facades remain unsupported; additions remain draft/unverified and cause strict mode to fail. An additional Actions workflow performs a live Thorpe Park-area download check and retains its evidence; offline tests independently verify conflict handling and actual supplemental blocks in a packaged 1:1 Bedrock world.

The reader explicitly labels rows from the selected `buildings/building` partition because its Parquet files can omit partition fields. Conflicting partition labels fail rather than being overwritten. A source without an upstream record ID must provide provider, resource and version; the decision is marked `provider_resource_version_only`, so source-level traceability is not mistaken for an independently addressable upstream observation.


## Automatic bridge-deck candidates

Explicit `bridge=yes`/`bridge=boardwalk` transport centerlines may now use compatible projected-metre terrain and surface rasters at 1 m or finer sampling, with the same declared vertical datum. Only simple open 4–500 m spans, 1–20 m transport widths and a 1 m voxel grid are supported. Tunnels, stacked/negative layers, steps, ride tracks, multipart/closed spans and spans clipped by the build boundary still require stronger absolute-elevation evidence. `layer` is never converted into height.

Every station (at most 1 m spacing) needs three transverse samples with at most 0.75 m surface variation; longitudinal deck changes must not exceed 0.5 m per metre. Both ends must meet terrain within 1 m, with two-metre exterior approach checks. At least half the central-half samples must show 1.5 m clearance, and voxelisation must retain at least a two-block gap somewhere. Every emitted column needs finite DTM/DSM values within the supported clearance range, must agree with its nearby longitudinal station within 1 m and cannot introduce disconnected height jumps or footprint gaps. No missing columns are interpolated. Per-span scans are capped at 100,000 checks and consume the shared build scan budget. These conservative thresholds are heuristics, not independently certified accuracy tolerances.

Accepted results remain `accepted_unverified`. They emit a single transport-material block at the sampled deck elevation, preserving the terrain below and the intervening air; thickness is an explicit one-block assumption. Supports, railings, underside geometry and bridge object classification are not invented. Falling sand/gravel surfaces use a documented stable-stone approximation where structural support is unknown. Profiles retain source IDs, height/clearance and connection metrics, budgets and rejection reasons in `bridge_profiles`; every accepted candidate adds strict-mode warnings. The EA [last-return DSM description](https://environment.data.gov.uk/dataset/9ba4d5ac-d596-445a-9056-dae3ddec0178) includes vegetation and vehicles as well as buildings and terrain, so smoothness and clearance alone do not certify a measured bridge deck.

Validation against the saved automatically acquired Thorpe Park evidence: four transport spans fail surface slope/transverse consistency, one crosses the park build boundary, and one is stacked. Two additional bridge-tagged log-flume segments are ride geometry, not transport decks. No new Thorpe Park bridge blocks are justified by this evidence. Tests independently cover a supported synthetic span, numeric clearance, missing/coarse/nonfinite data, disconnected approaches, canopy/rail/spike rejection, datum/budget limits, clipped and stacked spans, and an actual Bedrock deck with air below after export/read-back.

Attraction-only extents and coaster centerlines are reported and omitted from physical reconstruction rather than extruded as generic iron outlines. Attraction tags preserve independently mapped building, transport, parking or water types. Cached attraction-only features are also withheld by the build engine. Detailed ride components require verified physical geometry/elevations.

The estimated Wicker Man preview also recovers acoustic and landscape detail
from drawing 373/95/7 B: four legend-matched 1.4 m sound-screen strips,
one provisional sound-tunnel footprint, 97 circular proposed tree symbols
and 12 pattern-matched ground-cover areas. Curved symbols retain their geometry;
legend artwork is excluded. Planting skips reconstruction paving and track or
building clearance. Oak/spruce logs and persistent leaves use generic preview
shapes, with approximate half-evergreen styling, not individually bound species
or surveyed mature heights. The sound tunnel uses an estimated four metres of
clearance above the preview rail; missing section height remains unknown.
Screens rasterise to two blocks high and at least one block thick.
Station-complex roofs now use provisional gables: a 30-degree pitch estimate,
median DSM ridge guide and minimum four-metre eaves, with generic timber palette.
Exact roof profiles, uniquely bound fence/wall routes, 1:3 earthwork extents and
finished effigy geometry remain unresolved. `wicker-man-details.json` and
`wicker-man-detail-candidates.geojson` retain candidates and withheld categories.
The council section/elevation endpoints remain unavailable; no missing drawing
is silently replaced with a claimed measured detail.

### Full Alton Towers draft from retained inputs

```sh
python -m voxel_mapper.alton_world --source-output FULL_PARK_ACQUISITION --wicker-output WICKER_DETAILS_OUTPUT --output NEW_FULL_PARK_OUTPUT
```

This builds inside the retained mapped park boundary, reuses mapped physical
features and the full-park EA composite DTM/DSM, and overlays finite cells of the
matched 2022 Wicker Man rasters. Raster CRS, cell resolution and alignment are
checked; missing patch observations preserve the underlying composite and mixed
dates remain explicit in lineage. Wicker Man preview geometry is regenerated
in the park coordinate frame rather than copying incompatible local coordinates.
The Bedrock export uses each chunk's minimum dry-land elevation minus 16 blocks
as its artificial foundation, limiting fill on a large hillside park. These
foundations are not surveyed geology or bathymetry. All blocks/air and the
entrance-plaza connection are checked after reopening the world. This is a full
park-area draft, not a complete reconstruction of every ride: unmodelled
attraction outlines are still withheld from physical track generation. Existing
outputs are never overwritten.

X-Sector reconstruction has started with an opt-in full-park station overlay and
Smiler/Oblivion track topology audit. Run `python -m voxel_mapper.xsector --help`;
see [X-Sector reconstruction](docs/xsector-reconstruction.md) for evidence,
verification and unresolved 3D ride controls.

The Smiler lift prototype was withdrawn after visual review. Its generator now
refuses world output and provides an audit-only route map and measured 2022
surface observations. See [Smiler reconstruction](docs/smiler-reconstruction.md)
for the evidence and unresolved as-built controls.

Park-wide path/plaza recovery and material patterns are available through
`python -m voxel_mapper.park_paving_plans` and `python -m voxel_mapper.park_paving`.
See [park paving](docs/park-paving.md) for bounded OSM material inheritance,
planning evidence and vanilla-block palettes.

Planning path-side details: see [docs/park-details.md](docs/park-details.md) for reviewed rock, planter, wall and building extraction and the additive V5 world pass.

### Partially occluded gable source evidence

The downstream [short-gable review](docs/automatic-partial-gables.md) recovers
short original strokes and retains competing partial intersections. Cross-threshold
stability and complete wing geometry remain held; the main roof is unchanged.

### Grayscale gable evidence and plan directions

The [source-gradient review](docs/source-gradient-gables.md) checks bright short
edges across two contrast cutoffs and retains original floor/roof directions.
Consistent NW source evidence remains separate from unresolved wing identity,
eaves, true pitch and depth; no new wing mesh is accepted.

The [roof-junction review](docs/roof-source-topology.md) connects original plan
strokes before comparing all relative-position hypotheses. One source candidate
agrees, while its outer rails retain a half-metre tail beyond the ridge. Full
depth, eave heights and physical correspondence remain unresolved.

The [preshow source review](docs/preshow-reference-evidence.md) recovers the
dedicated checksum-verified elevations, recognizes numbered cardinal captions,
and fixes staggered-caption crops. Original roof-sheet references now link to
three additional preshow views; source visibility and geometry holds remain.

The [preshow level and geometry review](docs/preshow-level-geometry.md) binds
separate original level labels and extracts own-source ridge/fascia candidates.
It exports conditional roof patches bounded by original plan caps; rail tails,
physical correspondence, walls and world placement remain unresolved.

The [adjoining-roof review](docs/pyramidal-roof-junctions.md) detects an original
four-spoke roof graph and traces both retained rail tails along its boundary.
Six taller-roof inspection variants expose an open vertical join; second-threshold
support, wall closure, physical correspondence and world placement remain held.

The [original-contrast fascia review](docs/source-gradient-fascia.md) recovers
fascia-edge support at both ink thresholds and both contrast cutoffs. It adds a
strip on one observed perimeter edge; the opposite shared-cap interface stays
open, and earlier literal-column holds remain unchanged.

The [source-caption coverage review](docs/source-caption-coverage.md) finds
printed elevation targets independently of artwork crops. All eight readable
roof references now have source-caption candidates; two still need usable
artwork assignments. Revised site sections are recovered for the next interface
check, with original visibility holds and shared-cap closure still unresolved.

The [section roof leader review](docs/section-roof-leaders.md) links four original
numeric labels to source leaders and roof strokes. Three closed section outlines
conditionally agree with the existing apex/eave heights; five alternatives,
section projection, physical correspondence and shared-cap geometry stay held.

The [section projection review](docs/section-roof-projections.md) tests the
original three-spoke section groups against the roof plan. All 24 orientation
candidates remain supported; half show the shared cap and half hide it. Face
assignment now has an explicit ambiguity gate and requires independent cut or
adjoining-feature evidence before a wall/fascia join can be generated.

The [whole adjoining-ridge review](docs/section-adjoining-ridges.md) tests both
original ridge endpoints against whole section strokes. AA and CC each retain
two conditional orientations, both showing the shared cap. GG has no supported
whole ridge match in the checked region. All parent cameras are retained;
physical identity, reflection, datum and join surfaces remain unresolved.

The [original site-roof correspondence review](docs/site-roof-correspondence.md)
matches the architectural roof and whole adjoining ridge to a source-only roof
graph on the revised site plan. One rotation and one reflection remain supported
at the original scales. The nearby Station label supplies context; physical
identity, section direction, geographic placement and wall closure stay held.

Existing courtyard expansion: [Wicker Man + Mutiny Bay courtyard mapping](docs/mutiny-courtyard-expansion.md), retaining current Wicker geometry with provisional existing-plan floor/outlines.

Mutiny Bay and Katanga Canyon: [original-plan source handoff and remaining mapping blockers](docs/mutiny-katanga-expansion-plans.md). Includes four Mutiny Bay PDFs, a Katanga kiosk plan/elevation bundle and an original high-resolution restaurant plan; two further Katanga booklets remain unavailable.

Current Wicker/courtyard geometry: [OSM/OSTN15 alignment and EA terrain preview](docs/wicker-osm-terrain-alignment.md), with fixed-scale map registration, held-out checks and explicit uncertainty.

Finished floors and path grades: [source FFL/LiDAR comparison and step hotspots](docs/wicker-finished-floor-path-review.md), with raw terrain kept separate from rounded blocks and no unverified grading changes.

Conditional floor prototype: [Wicker floor plates, provisional plinths and bounded grading](docs/wicker-floor-foundation-preview.md), with explicit datum assumptions, 17 path-cell adjustments and separate entrance-access holds.

Architectural access review: [Wicker openings, stair flights and roof-versus-wall roles](docs/wicker-building-access-review.md) maps eight proposed access features and explains why the three station edge samples are not confirmed entrances.

Wall-based world prototype: [Conditional architectural floors and shop shell](docs/wicker-wall-shell-preview.md) exports three corrected floor studies and one source-height shop shell, with explicit datum, access and display-geometry assumptions.

Station/preshow extension: [Source-height slab roofs, connected upper floors and provisional hollow undercroft](docs/wicker-station-preshow-world.md) retains the corrected shop and adds a bounded estimated entrance flight with native block-state checks.

Station access update: [Half-step connection to retained paving and basement outline evidence](docs/wicker-station-access.md) replaces the one-block entrance rise and records two original basement wall gaps without inventing a queue or stair connection.

Basement alignment: [Shared building outlines, original queue edges and exact replacement conflicts](docs/wicker-basement-alignment.md) aligns the lower plan with a held-out corner check and preserves the world while upper-wall and entrance conflicts are reconciled.

Aligned preshow world: [Floor-led walls, recentered slab roofs, basement openings and connected queue deck](docs/wicker-aligned-preshow-world.md) applies the alignment while preserving the shop and reporting metre-grid paving aliases and remaining lower-access assumptions.

Maintenance construction: [Source-height slab roof, timber walls and lower stone course](docs/wicker-maintenance-building.md) builds the marked maintenance footprint while preserving the existing park and recording the station/service-door voxel overlap.

Timber track construction: [Reference-style lattice and first HP1–LP1–HP2 section](docs/wicker-timber-track-section.md) adds 98.9 m of source-bound running deck and 41 symbol-derived support frames, with explicit interpolation/banking assumptions and native clearance checks.

The [track-only reference revision](docs/wicker-track-only-reference.md) replaces
support frames with the user's slab, fence and trapdoor pattern. Run the timber
track generator with `--track-only` to rebuild the existing 98.9 m section from
the maintenance-built park; the rest of the route remains plan guides.

The [full track-only layout](docs/wicker-full-track-layout.md) extends the reference
slab/fence/trapdoor style around the complete plan centreline, with no supports.
`python -m voxel_mapper.full_track_world --help` lists its inputs. Fourteen printed
levels guide a provisional profile; approach/crossing estimates, the short closure
and local terrain/building passage changes are explicitly recorded.

The full-layout generator now checks track elevation against the original terrain
and neighbouring banks. Outdoor trenches are removed; the preshow section runs
beneath the restored upper floor and roof. [Elevation correction details](docs/wicker-full-track-layout.md)
include covered-slot estimates and reported planning/terrain level differences.

[Solid steep-track steps](docs/wicker-steep-track-deck.md) use matching full wood
blocks or touching half slabs around one-metre rises, preserving the corrected
running heights and the existing park.

The [dense Wicker Man trestle reconstruction](docs/wicker-dense-trestle.md) recovers
smaller outer footing marks as well as main support rows. Timber uprights and
straight crossmembers use separate planes from nether-brick diagonals, with
oriented gate joints and trapdoor plates. Blocked source positions are reported.
The Alton workflow automatically passes verified replay catalogues into Wicker generation and preserves them in the next source bundle. New application references and pinned drawings no longer depend on the historical seed catalogue. See [automatic generation handoff](docs/source-bundles.md#automatic-generation-handoff) for local options and validation.
