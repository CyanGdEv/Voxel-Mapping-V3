# Construction, elevation and OS map integration

The development build removes the 100,000-record preview cap. The generation worker writes every placement to a durable binary spool. The desktop pulls bounded pages; a separate browser worker composes the export palette and meshes exposed faces in 16-block sections. Rendering can pause while generation and export continue. Library entries with a spool support construction replay. Textures are original pixel art; users can optionally load their own Java resource pack. Material assignments remain inferred.

## Terrain

Use **Create World → Import elevation grid (.asc)** to import an ESRI ASCII elevation grid in British National Grid (EPSG:27700), such as an extracted OS Terrain 50 grid. Select Terrain and an area entirely covered by the imported file. Missing/outside cells fail generation instead of generating flat replacement heights. The source grid is copied to the private job folder and its hash and resolution recorded in provenance.

The generator emits a four-block surface shell. Features without explicit base elevations follow each ground column. Sampling uses the nearest grid cell, so Terrain 50 retains 50 m source resolution even though Minecraft blocks are 1 m. This does not reconstruct geology, measured roofs or underground structures. Check the original elevation dataset licence before distributing a world.

Automatic Terrain 50 download is not implemented. The official catalogue was reachable during development, but this workspace blocked the redirected dataset download; no genuine elevation acquisition is claimed from that test.

## OS maps

Enable **OS Maps API** in your OS Data Hub project, save its project API key in the desktop wizard, and choose **Test OS map connection**. On the Create World map, use the layer control to choose **OS Outdoor**. This is a map background, not reconstruction geometry.

Native Python requests read the key from the operating system vault and send it in the `key` HTTP header. The renderer receives only image data. Keys are never placed in tile URLs or stored in settings/worlds. Authentication, permissions and provider quota failures produce explicit errors. Tile attempts now reserve the same locally enforced budgets and appear under `os-maps`; cache hits avoid requests. Local counters are not provider balances. No valid private OS credential was available for an end-to-end successful authenticated test in the development environment.

Official references:
- https://docs.os.uk/os-apis/core-concepts/authentication
- https://docs.os.uk/os-apis/accessing-os-apis/os-maps-api
- https://osdatahub.os.uk/downloads/open/Terrain50

## Validation

Python tests cover terrain cell heights, out-of-coverage rejection, grounded features, native Java and Bedrock terrain exports, OS header-only authentication and permission failures. Construction tests cover hidden faces, overlap priorities, water, placement attributes and retention beyond 100,000 records. A Qt desktop run replayed all 22,116 genuine Elizabeth Tower OSM reconstruction records; the final 21,464 blocks matched the validated Bedrock world, with no JavaScript console errors.
