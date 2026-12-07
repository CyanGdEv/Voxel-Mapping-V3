# Voxel Mapper Studio — first vertical slice

Game-style local web shell, deliberately independent from the production exporter.
No external frontend dependencies, no live map or premium requests from the UI.

## Run locally
From the repository root, install the existing GIS and Bedrock extras using
`python -m pip install -e ".[gis,bedrock]"`, then run
`python -m studio.server` and open http://127.0.0.1:8765.

The **Preview printing** action works without GIS packages and renders a 16-second
procedural sample, with a count of the sample columns/blocks represented.
It is not a reconstruction or a benchmark. The actual named-park public builder
is launched in a separate process only after clicking Generate.
The existing public builder requires network access and native dependencies.
Its exact preset grids are authoritative; the display coordinates are approximate.
Export becomes available only after the builder reports a successful archive
roundtrip and the Studio verifies SHA-256 and archive structure.

## Not implemented yet
- Native desktop packaging (Tauri or another shell).
- Live map tiles, address geocoding, aerial layers, precise projected grid mapping.
- Custom bounds or layer filters in the reconstruction engine.
- Java Anvil exporter; edition selector intentionally blocks unsupported exports.
- Secure key onboarding, provider authentication, enforced request budgets.
  The public-only prototype does not collect/store the key or claim budget enforcement.
- Real geometry batch events and GPU chunk preview; Canvas demo uses synthetic terrain.
- Cancel/resume, crash recovery, persistent library indexing and useful per-stage logs.

## Next milestones
1. Extract a common validated generation request and provider budget guard.
2. Add a geocoder and a properly licensed basemap, then align selections to the
   native metre grid. Pass exact bounds and layer policies through the existing pipeline.
3. Stream typed block batches, stage events and counters from the packer/exporter.
   Use instanced or chunk-meshed geometry with real preview counts.
4. Introduce edition-neutral block states and a Java exporter with readback tests.
5. Add OS-native credential storage, verified quota accounting and a Windows package.

## v0.2 map integration
Set `VOXEL_STUDIO_TILE_URL` to a licensed HTTPS XYZ tile template with {z}/{x}/{y}, and `VOXEL_STUDIO_MAP_ATTRIBUTION` to the provider's required attribution. Set `VOXEL_STUDIO_GEOCODER_URL` to a licensed Nominatim-compatible HTTPS search endpoint. No provider is configured by default. Do not deploy shared public OSM endpoints without an application-wide quota/cache policy; see https://operations.osmfoundation.org/policies/. Explicit searches only; local memory caching and rate limiting. Tile requests occur only for visible tiles. Do not embed secret keys in tile URLs. Browser clients receive the configured tile template.

Selection validation uses a locally installed accurate OSTN15 transform when available, rounds the projected envelope outward to 16 m boundaries and enforces a 4 km² aligned cap. It does not guarantee coverage; no network acquisition occurs during planning. Arbitrary bounds remain blocked from export until the public pipeline is generalized and independently tested. Existing named preset generation is unchanged.

## v0.3 experimental custom areas
Choose a rectangle, prepare the UK coordinate grid if needed, validate the extent, and acknowledge the experimental inspection mode. Only Bedrock, default layer settings, and public sources are supported. Grid alignment expands to full chunks and the exact aligned grid is revalidated in the worker. No premium API key is used. Incomplete DTM, invalid source grids, missing safe spawn, vertical range or archive readback failures stop export. The public inspection mode deliberately withholds inferred roofs/walls, vegetation and rides; mapped building DSM surface markers may remain. It is not equivalent to the premium production park pipeline. Local and live provider integration testing is required before release.

Custom-area jobs also expose actual stage events through local polling. Preview block counts still refer to the procedural animation, not generated world geometry. The Studio CI installs NumPy so the small-grid spawn test is mandatory.

## v0.4 real voxel preview
The public preset and custom-area adapters optionally compose a contiguous centre sample of up to 6 × 6 chunks from the exact hash-checked packed world using the same `chunk_volume` function as the native exporter. The sample shrinks if the exposed block count exceeds 80,000. The renderer uses GPU-instanced cubes with a bottom-up 16-second reveal, simplified colours and block shapes. Preview counts refer only to actual exposed voxels in the sample; the total non-air sample count and sample/whole chunk counts are shown separately. This is not whole-world coverage, native textures or live full-export progress. The animation begins only after reconstruction produces the sample; the exporter runs independently. If WebGL or composition fails, the UI reports the missing preview rather than substituting a fictional landscape. A demo remains available separately. Browser/runtime and live-world integration tests remain necessary.

## v0.5 API setup and budgets
Install `python -m pip install -e ".[gis,bedrock,studio]"`. Use the Data Sources page to save a key into Windows Credential Manager, macOS Keychain or a supported Linux desktop vault. Unsupported or plaintext backends are rejected. The explicit connection test makes one metered request to the fixed OS WFS capabilities endpoint, no redirects. It checks advertised layer names, not paid feature entitlement or provider quota. The provider's required query credential is sent over HTTPS only; the key is never returned to the UI, written to the ledger, or included in error messages. Premium acquisition remains disabled.

A SQLite ledger under the user's home directory persists UTC daily/monthly counters and a generation limit. A transactional reservation occurs before each Requests HTTPAdapter send in the dedicated worker; redirects and failed sends count conservatively, internal retries are disabled/rejected. Generation caps cannot be increased for an active job by changing settings; lowering limits applies immediately. A blocked generation fails without further counted requests. This only covers the current public workers' Requests transport and the explicit OS connection check; browser tiles, geocoding, manual datum downloads, other applications and provider billing are outside scope. Initial public acquisition estimate 5–6 attempts, not a guaranteed total. Test locally with your own key and vault; CI uses mocks only.

## v0.6 monetary usage and estimates
Premium Plan only: verified 2026-12-02 against https://osdatahub.os.uk/support/plans (£1,000 monthly free eligible premium transactions, £0.19 per premium WFS/NGD feature transaction up to 100 features, excluding VAT and Places). The Studio stores manual account-wide usage by UK calendar month, plus a conservative local reserve that may double count amounts already included by OS. No verified live account balance API is connected. New month requires a new manual balance; external spending is not visible. Defaults: £25 per-generation reserve, £50 safety buffer. Monetary reservations use integer pence in the same SQLite transaction as request reservations. Public workers reject OS endpoints and report £0 premium cost. No premium acquisition is enabled, and the WFS cost classification is a future adapter contract only. The future WFS estimate is a user-provided page-count scenario for the base four-tile, three-layer, 30-page maximum per layer (360 pages, £68.40), not an estimate of the full supplemental pipeline or a promise of actual usage. No cache/density forecasts are claimed. Price review and end-to-end guarded premium integration required before enabling paid mode. Local ledger is not a provider-side spending cap.

## v0.7 experimental premium integration
Default OFF. To test locally after checking the OS API terms and your own derived-world licence, set `VOXEL_STUDIO_ENABLE_PREMIUM=1` before launching Studio (PowerShell: `$env:VOXEL_STUDIO_ENABLE_PREMIUM='1'`). Never enabled in GitHub Actions. Use a saved vault credential, current account-wide manual allowance, an explicit private-use acknowledgement and per-job spending approval. Named Bedrock presets only, default current production settings; custom-area premium, Java, other paid services, billing reconciliation and automatic density prediction remain unimplemented. Existing MasterMap and NGD acquisition routes are classified before transport; all OS attempts (even metadata or failed sends) conservatively reserve £0.19 and count against request and money caps atomically. Unknown OS operations, excessive feature page sizes, and other OS hosts are blocked; no automatic retries. Base upper bound 364 MasterMap + 461 NGD attempts = 825 × £0.19 = £156.75, not a forecast or actual bill. Public supplements also consume HTTP cap. Smaller authorised caps can stop a run, including after some requests were spent; blocked jobs never publish downloads. Private files stay under the user's local world directory; no CI or artifact upload. The key is loaded inside the worker from the OS vault, not arguments or logs. Preview is optional and composed from the actual packed volume. No live paid requests made by tests; integration requires authorised local testing.
