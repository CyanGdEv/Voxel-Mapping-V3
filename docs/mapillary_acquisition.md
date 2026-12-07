# Mapillary acquisition (phase 5)

Bounded Graph API v4 image search; metadata only by default. Uses an environment token and explicit bounding box. Returns non-panoramic images with usable coordinates, contributor attribution, capture date, heading and sequence. Deduplicates IDs, flags capped results (not an exhaustive coverage claim), selects downloads round-robin across sequences, validates thumbnail hosts/size, and reuses hash-checked local JPEGs. No credential or signed thumbnail URL is written to the inventory.

Run locally or in an authorized Actions environment:
```
python -m tools.acquire_mapillary --bbox -1.903 52.983 -1.88 52.995 --output output/mapillary --limit 500
# Opt-in only, after confirming imagery terms:
python -m tools.acquire_mapillary --bbox -1.903 52.983 -1.88 52.995 --output output/mapillary --limit 500 --max-images 30
```
Set MAPILLARY_ACCESS_TOKEN via environment or GitHub repository Actions secret. Metadata and imagery remain unregistered: do not treat camera position as facade position, sequences as proven independent captures, or images as training labels. Register and review views before constructing the phase-4 photos manifest. No live imagery or real training labels are included. The optional CI pilot uses metadata only and skips if the token is absent. Mock tests verify filtering, budgets, attribution, duplicate grouping and token isolation. Mapillary API documentation: https://www.mapillary.com/developer/api-documentation/
