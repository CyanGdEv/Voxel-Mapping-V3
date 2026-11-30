# Building surface continuity correction

Found that the prior single-sample roof skins lacked vertical faces between neighbouring roof columns at different heights. Added bounded vertical roof seam faces and one-hop local plane interpolation for 22 enclosed missing roof cells. Local interpolation requires three non-collinear original neighbours within 2.5m, at most 2m height spread, plane residual at most 0.35m, slope at most 1:1 and target inside the support hull. No inferred cell becomes a new anchor; courtyard holes and exterior footprint edges are not extrapolated.

Final plan adds 1,174 blocks with zero changes to any previously placed building block. Native re-extraction verifies all 8,551 building blocks: 3,378 grey wool, 3,252 white wool and 1,921 current-version native white wool slabs. The same 22 feature candidates are reconstructed; other buildings remain withheld. 312 footprint roof cells still lack accepted support and remain unknown. No complete-shell accuracy or in-game inspection is claimed. Four roof geometry/interpolation regressions pass.

Deliverable: `/workspace/shared/downloads/os-structures/Alton_Gardens_Buildings_Continuity.mcworld`; adjacent receipt has exact blocks. Source pre-building world remains unchanged. This supersedes the previous building preview for the continuity experiment, without promoting inferred geometry to measured evidence.
