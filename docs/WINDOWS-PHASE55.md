# Phase 55 backend port candidate — Windows x64

This candidate runs the advanced Phase 55 reconstruction engine by default: EA native 1m DTM/DSM, LiDAR evidence, OS MasterMap/NGD, material processing and source audits. It does not automatically fall back to the foundation preview or Terrain 50.

Download VoxelMapperStudio.exe and run it directly on Windows x64. Python, Node.js and GitHub Actions are not required for generation. The application is a portable, unsigned development candidate.

## Setup

1. In your OS Data Hub project, enable OS Features with the required MasterMap area/line/point datasets and the OS NGD datasets permitted by your account. OS Maps API is optional for viewing maps; a Maps-only key does not grant reconstruction access.
2. Save your project API key in the app. It is stored in the Windows credential vault. Setup checks the required product metadata.
3. Select an area covered by the English EA datasets. Leave the latest engine selected and choose native Bedrock output. Start with a small area and review your request limits before generation.
4. Generate locally. Missing required data, quota/permission failures and validation errors stop the job; they do not select a lower-detail engine.

Existing request limits are preserved. If an earlier installation still has the legacy 20-request cap, full acquisition can reach that cap; change it explicitly in Settings if your provider plan permits. New installations start at 100 attempts per generation, 500 daily and 2,000 monthly. These are local application limits, not provider quota balances. Provider terms and charges still apply.

Premium source and intermediate datasets remain in the private app-data directory. Only the verified world is copied to the chosen export folder. Review dataset licences before distributing derived worlds.

## What has been checked

The Windows build runs the reconstruction tests and then tests the packaged executable itself. The frozen diagnostic covers synthetic 1m DTM/DSM reconstruction, compressed LAZ decoding, Phase 55 density/roughness features, classifier execution, policy-file hashes, frozen helper processes and native archive/voxel readback. The accompanying JSON labels diagnostic inputs as synthetic. A separate genuine EA 1m test is documented in the repository, with synthetic geometry clearly distinguished from measured elevation.

The native storage port preserves the backend's composed volumes and 88-entry native palette without distributing Amulet Core. The full engine targets Bedrock 1.21.120. Exact Java translation for this backend, Minecraft-client certification and an authorised same-area comparison with the previous advanced-backend world remain release gates. This candidate is not an end-to-end quality-parity certification.

Source and validation details: https://github.com/CyanGdEv/Voxel-Mapping-V3/pull/188
