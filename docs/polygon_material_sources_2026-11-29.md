# Polygon material evidence audit — 29 November 2026

The audit attaches spatially scoped material evidence to the 594 cached Alton Towers surveyed surface candidate polygons. It accepts no new material labels and changes no world blocks.

## Executed results

- 17 polygons intersect existing reviewed material cells. Only those cells retain their reviewed labels.
- 127 polygons intersect explicit OSM highway surface tags.
- 64 polygons intersect OS NGD PathLink surface constraints.
- Counts overlap; these are not independent votes.
- Statuses: 413 unknown, 108 single mapped material candidates, 53 broad surface information only, 17 reviewed patches present, three mixed/conflicting.
- Candidate material counts, including polygons containing reviewed patches: 111 asphalt, one boardwalk, two metal. These are mapped candidates, not independently verified physical materials.
- Zero entire polygons verified; zero new accepted labels; zero world blocks changed.

331 NGD PathLinks were acquired with complete pagination in four feature requests: 308 Made Sealed, 13 Unmade, five Made Unknown, five Made Unsealed. No additional premium requests are needed to reproduce the local audit.

## Sources and what they establish

| Source | Useful evidence | Assignment limit |
|---|---|---|
| [AccessAble Gardens survey](https://www.accessable.co.uk/alton-towers-resort/access-guides/the-gardens) | The steep accessible route is described as tarmac; steps restrict access to the centre. Full page retrieved and checked. | Locate the described route before assigning polygon segments; not all Gardens paths are asphalt. Observation date not established. |
| [AccessAble Towers Street](https://www.accessable.co.uk/alton-towers-resort/access-guides/towers-street) | Indexed guide describes block paving. | Search-index lead; repeat direct retrieval failed. Block paving does not distinguish brick from concrete/stone units. |
| [AccessAble Mutiny Bay](https://www.accessable.co.uk/alton-towers-resort/access-guides/mutiny-bay) | Indexed guide distinguishes tarmac and block paving. | Mixed area, requires located boundaries; repeat direct retrieval failed. |
| [AccessAble Wicker Man shop](https://www.accessable.co.uk/alton-towers-resort/access-guides/wicker-man-shop) | Indexed guide describes block paving on the approach. | Approach only; not the whole ride or queue. Repeat direct retrieval failed. |
| [OS NGD surface definitions](https://docs.os.uk/osngd/code-lists/code-lists-overview/surfacetypevalue) | Authoritative made/sealed/unsealed classification. | Made Sealed cannot identify asphalt, concrete or paving blocks. |
| [OSM](https://www.openstreetmap.org/) | Explicit surface tags matched to polygon interiors; per-feature URLs in CSV. | Tags may be stale or share OS/aerial lineage; paving_stones remains unspecified paving. |
| Existing geographically registered reviewed labels | Local brick, stone, asphalt and generic paving observations. | Exact reviewed raster cells only; overlapping/rotated samples are not independent corroboration. |
| [Official garden tour](https://www.altontowers.com/media/cs0j35gy/self-guided-alton-towers-garden-tour.pdf) | Landmark/route locator lead. | Not a paving specification. |

Planning landscape/hardworks drawings with material legends would provide stronger precise material evidence, but no newly retrieved, aligned as-built material schedule was accepted in this cycle. Proposed works must be checked against construction dates and actual imagery before use.

## Reproduction and safeguards

`python -m tools.audit_polygon_materials --survey SURVEY.geojson --osm OSM.geojson --ngd NGD.geojson --reviewed PACKED_DIRECTORY --output FRESH_DIRECTORY`

`voxel_mapper.os_survey.acquire_ngd_path_surfaces` provides bounded authenticated acquisition and private caching. Pagination validates the exact HTTPS host/path before forwarding credentials. Credentials are stripped/redacted from stored links.

Matching uses a 0.2m interior inset, at least 2m line overlap or 4m² area overlap. The original polygon geometry and holes remain unchanged. Bridge/tunnel mismatches cannot create precise candidates. Multiple materials remain mixed; neither broad OS categories nor generic OSM paving become brick or stone labels. No calibrated confidence is claimed.

Private outputs: `/workspace/evidence/polygon-material-evidence-2026-11-29/audit/` contains a per-TOID CSV, original polygons with appended evidence and aggregate report. Premium geometry stays outside Git; redistribution rights remain unverified. Public guide content is linked rather than republished.

Validation: 12 targeted regression tests passed, covering existing survey intake, material patterns, hole/boundary exclusion, mixed materials, vertical compatibility, broad classes and pagination credential boundaries. Minecraft material patterns remain rendering choices; this audit does not apply them to a new world.
