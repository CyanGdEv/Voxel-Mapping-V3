# Mutiny Bay material world trial — 29 November 2026

Executed `tools.prepare_path_material_trial` against the hash-verified registered Mutiny Bay reviewed imagery and existing ground-only payload, then exported with the existing native Bedrock ground exporter. Source crop is x=384..703, z=320..575 on the original BNG grid: 320×256 metres, 320 chunks. It is a standalone ground-only derivative; the park baseline archive is preserved.

510 surface blocks differ from the same crop of the baseline payload. Existing reviewed brick labels receive a display-only bond accent; reviewed stone patches receive neutral stone blocks selected by observed image brightness. These are experimental palettes, not recovered physical paving patterns. Unknown materials remain unchanged. 74 dark/near-clipped image samples were withheld by an explicit heuristic, not a calibrated shadow model. No model was trained and no new material labels were accepted.

Verified exact preservation of all cropped DTM elevations, measured terrain arrays and accepted ground labels. Nine targeted regressions pass. Export/re-extraction reproduced the native database; all 510 changed blocks were independently reopened through Amulet and matched their specified positions/materials. Minecraft client testing has not been performed.

Deliverable: `/workspace/shared/downloads/mutiny-material-trial/Mutiny_Bay_Material_Trial.mcworld`, 242,370 bytes, SHA256 dfbe77cd209489d354d9dc1ce023ecfde73663932f83df29b025f3a07c69d2aa. Spawn is at crop centre. `before.png`, `after.png`, `perspective.png` are schematic terrain/palette renders, not Minecraft screenshots. `changes.json` lists each surface substitution and its reviewed label/observed RGB.

No extrapolation to complete polygons or the Gardens occurred. Residual shadows, wetness and weathering remain limitations. Existing surveyed boundary accuracy is not newly validated. Trees/buildings/rides are omitted from this bounded ground-only preview. The original world remains available unchanged.
