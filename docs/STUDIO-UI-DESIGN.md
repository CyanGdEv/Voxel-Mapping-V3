# Simpler Studio interface

The default flow is place → world name → Build world. The latest backend remains selected; no reconstruction flags or quality policies change. Engine selection, export formats and provider controls live in Advanced build settings. Layer and terrain controls and planning estimates are collapsed separately. Detailed backend statistics remain available in Build view without crowding the main progress display.

The visual language uses original block forms, squared controls, grass-green accents and readable system-independent bundled typography. It does not copy Minecraft textures, logos or fonts, or imply official affiliation. Minecraft edition names describe export compatibility.

Navigation uses Home, New world, Build view, My worlds, World data and Settings. Consumer wording uses worlds, builds, blocks and chunks; detailed source limitations and export verification remain accessible. Full-detail mode remains Bedrock only; the edition control explains Java availability in Advanced settings.

The public browsing map uses OpenStreetMap tiles with attribution. The previous CARTO endpoint returned API-key-required tiles during visual checks. OS map access remains an optional existing authenticated layer.

Validation: frontend production build; seven construction renderer tests; native Qt WebEngine checks at 1440 and 800 px with no horizontal overflow or JavaScript console errors. Existing controls keep their IDs and desktop bridge handlers. Headless screenshots verify layout, not GPU rendering performance or live data coverage.
