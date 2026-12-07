# Simpler Studio interface

The default flow is place → world name → Build world. The latest backend remains selected; no reconstruction flags or quality policies change. Engine selection, export formats and provider controls live in Advanced build settings. Layer and terrain controls and planning estimates are collapsed separately. Detailed backend statistics remain available in Build view without crowding the main progress display.

The visual language uses original block forms, squared controls, grass-green accents and readable system-independent bundled typography. It does not copy Minecraft textures, logos or fonts, or imply official affiliation. Minecraft edition names describe export compatibility.

Navigation uses Home, New world, Build view, My worlds, World data and Settings. Consumer wording uses worlds, builds, blocks and chunks; detailed source limitations and export verification remain accessible. Full-detail mode remains Bedrock only; the edition control explains Java availability in Advanced settings.

The public browsing map uses OpenStreetMap tiles with attribution. The previous CARTO endpoint returned API-key-required tiles during visual checks. OS map access remains an optional existing authenticated layer.

Validation: frontend production build; seven construction renderer tests; native Qt WebEngine checks at 1440 and 800 px with no horizontal overflow or JavaScript console errors. Existing controls keep their IDs and desktop bridge handlers. Headless screenshots verify layout, not GPU rendering performance or live data coverage.

## Build-area selection and feedback

Selection remains a rectangular polygon because the backend accepts a bounding box. Its fill, high-contrast outline, large corner handles and centred dimensions distinguish it from the underlying map. A persistent card shows dimensions, area, validity and next action. Show area fits the selection; Clear removes it. Redraw can be cancelled with Escape or Cancel selection and restores the previous area. Drawing mode uses a crosshair and prevents accidental map panning. Empty and oversized selections disable Build world; large valid areas receive a warning. These UI limits are conservative and do not replace backend validation of projected, chunk-aligned bounds.

The shared icon SVG rule now excludes Leaflet's map renderer: its old 18 px dimensions clipped selection paths, even when corner markers remained visible.

Build status separates a short heading from the actual backend message. Error, pause, resume, cancellation and validated completion are distinct states. Requesting pause/cancel reports that confirmation is pending rather than claiming the engine has stopped. Evidence-only completion is distinguished from native world export. No percentages or time estimates are fabricated.

Additional validation: 12 frontend tests pass, including invalid areas, size limits, error precedence and evidence-only completion. Native Qt WebEngine gesture checks cover drawing, four handles, an enabled valid build, Escape restoring the area, clearing and cancelling an empty gesture, with no JavaScript errors. Visual readback confirms the selection path renders over real map tiles.
