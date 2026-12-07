# Construction, elevation and OS map integration

The development build removes the 100,000-record preview cap. The generation worker writes every placement to a durable binary spool. The desktop pulls bounded pages; a separate browser worker composes the export palette and meshes exposed faces in 16-block sections. Rendering can pause while generation and export continue. Library entries with a spool support construction replay. Textures are original pixel art; users can optionally load their own Java resource pack. Material assignments remain inferred.

## Terrain

Terrain is enabled by default. Choose an area in Great Britain and start generation: the worker discovers the current OS Terrain 50 ASCII package, downloads it over HTTPS, verifies its published checksum and opens only the selected British National Grid tiles. First use downloads approximately 160 MB; subsequent generations reuse the verified package. Cache expiry refreshes the catalogue, and an unchanged package hash avoids another download. Disabling cache forces reacquisition. Every catalogue/download/redirect attempt reserves the user’s request budget. Download byte counts come from actual received data.

The generator fills solid terrain columns to three blocks below the lowest selected surface. Features without explicit base elevations follow each ground column. Sampling uses nearest source cells: Terrain 50 retains 50 m resolution even though output blocks are 1 m. It does not measure geology, roofs or underground structures. Outside coverage, missing cells and checksum failures stop generation rather than substituting flat terrain. Source tile hashes and the source resolution stay in provenance. OS OpenData attribution and licence information remain attached.

Manual BNG ASCII import remains an optional advanced setting. It is no longer required for the normal workflow. Automatic elevation currently covers Great Britain; other countries require another elevation provider.

A genuine Mam Tor test downloaded the official package, generated a Java world from source heights of 470–496 m, and validated chunk/block readback. A second generation acquired no data. The live network check runs separately from offline tests and does not require GitHub Actions for user generation: desktop reconstruction runs the same Python acquisition code locally.

## OS maps

Enable **OS Maps API** in your OS Data Hub project, save its project API key in the desktop wizard, and choose **Test OS map connection**. On the Create World map, use the layer control to choose **OS Outdoor**. This is a map background, not reconstruction geometry.

Native Python requests read the key from the operating system vault and send it in the `key` HTTP header. The renderer receives only image data. Keys are never placed in tile URLs or stored in settings/worlds. Authentication, permissions and provider quota failures produce explicit errors. Tile attempts now reserve the same locally enforced budgets and appear under `os-maps`; cache hits avoid requests. Local counters are not provider balances. No valid private OS credential was available for an end-to-end successful authenticated test in the development environment.

Official references:
- https://docs.os.uk/os-apis/core-concepts/authentication
- https://docs.os.uk/os-apis/accessing-os-apis/os-maps-api
- https://osdatahub.os.uk/downloads/open/Terrain50

## Validation

Python tests cover automatic acquisition, verified cache reuse, budget enforcement, safe download locations, solid terrain columns, terrain cell heights, out-of-coverage rejection, grounded features, native Java and Bedrock terrain exports, OS header-only authentication and permission failures. Construction tests cover hidden faces, overlap priorities, water, placement attributes and retention beyond 100,000 records. A Qt desktop run replayed all 22,116 genuine Elizabeth Tower OSM reconstruction records; the final 21,464 blocks matched the validated Bedrock world, with no JavaScript console errors.
