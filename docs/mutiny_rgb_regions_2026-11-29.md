# Mutiny Bay RGB region trial

Replaces the rejected brightness-only/brick-accent approach with deterministic CIELAB colour clustering of registered, reviewed aerial paving observations. Original pixel positions and material labels are retained. Different chroma at similar brightness remains distinguishable. Four colour clusters are not claimed to be four physical materials or four connected regions.

Actual trial: 2,389 unique paving source pixel centres; 123 dark/near-clipped observations withheld and 136 green-colour contamination candidates withheld. Remaining 2,130 observations form four colour groups (253/1225/501/151 pixels). Screening thresholds are heuristics, not calibrated vegetation/shadow classifiers. No independent imagery or model training was added.

577 surface blocks differ from the original baseline crop, with zero new accepted labels or elevation changes. No arbitrary paving accents. Existing reviewed material identity restricts available block choices; approximate diagnostic block swatches are used, not measured texture averages. Brick remains brick; this limited palette cannot reproduce all tan/warm paving colours. Physical accuracy improvement is not established.

The existing exporter produced a standalone 320-chunk ground-only `.mcworld`. Re-extraction reproduced the native database. All 577 changed blocks were independently reopened through Amulet and matched, and DTM/measured terrain/accepted labels exactly match the baseline crop. Nine targeted tests passed. Minecraft client testing remains outstanding.

Private artifacts: `/workspace/shared/downloads/mutiny-rgb-regions/` contains `Mutiny_Bay_RGB_Regions.mcworld`, reviewed source RGB, colour-group overlay, approximate block render and exact change list. Black/dark background in source/region images means unsampled, not asphalt. Region overlay colours are diagnostic IDs, not physical colours. Other park/ground surfaces remain baseline preview defaults. The original world is unchanged.

Run `python -m tools.prepare_rgb_path_trial --base PACKED --archive REGISTERED_ARCHIVE --output FRESH_DIRECTORY`, then the existing `tools.export_raw_preview --ground-only` with the generated layout. Source and payload hashes are retained. No claim of whole-park coverage, recovered patterns or independent material accuracy.
