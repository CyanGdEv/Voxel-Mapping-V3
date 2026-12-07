# Thorpe Park bridge profile improvement trial

The user requested Thorpe Park as a richer bridge test. EA composite 1m DTM and last-return DSM were acquired for BNG 503040,167680–504064,168960. OS credentials are unavailable in this environment. Public OSM geometry was retrieved via the map API after Overpass failed. The source and provenance remain explicitly distinct from OS.

The intake contains 16 bridge-tagged ways plus three closed man_made=bridge footprints. Road bridges, Tidal Wave flume ways, floating and access=no structures are not conflated with pedestrian deck geometry. The bounded inspection world includes only three mapped bridge footprints and surrounding terrain/context paths; it is not a complete park recreation.

The profile method takes cross-section lower-quartile surface samples in overlapping 5m windows near each footprint's central band, then uses a 5-section median filter. It preserves longitudinal grade rather than reducing the whole bridge to one median elevation. Missing section data or abrupt interior jumps cause withholding. A single terminal metre may borrow nearby section height to suppress an isolated tree/parapet spike; affected bins are recorded with unmodified raw values. Such endpoint adjustments remain inferred.

Three candidates were generated:

- OSM 623099006: 75 slab cells, about 15.05–15.07m ODN.
- OSM 623099520: 88 slab cells, about 13.58–13.59m ODN.
- OSM 623101473: 740 slab cells, about 15.09–16.58m ODN, retaining the main bridge's approximately 1.5m rise.

Bridge widths derive from polygon coverage at 1m resolution, with all-touched raster cells. Context path widths use an illustrative 3m corridor and are not surveyed. Slab tops are quantized within 0.25m of the fitted profiles. Four-connected coverage and maximum adjacent height difference of 0.5m are checked before export. No missing supports, rails, under-deck cutouts or approach ramps are invented.

`Thorpe_Park_Bridge_Profile_Trial.mcworld` has 903 deck cells. Baseline terrain export received full-volume native verification across 4,677,632 voxels. The final patch/archive readback verified all 903 slab tops and two-block headroom. A native comparison confirms all unrelated voxels and biome bytes unchanged. Three tests cover preserving a rising profile, withholding an unobserved gap and rejecting an interior vertical jump.

This is a DSM-supported candidate extraction, not independent proof that every upper return is the walking deck rather than railing/covering. Entrances remain unverified. Composite survey dates vary by location. No raw-return validation or Minecraft client check was performed. The next useful comparison is bridge/approach detail from OS geometry or original classified returns, not promoting surface-profile fit residuals to real-world accuracy.

Sources: EA WCS public composites (OGL-3.0), OpenStreetMap contributors (ODbL 1.0, https://www.openstreetmap.org/copyright). Hashes and acquisition receipts are retained privately with the test data.
