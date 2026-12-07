# Windows executable

`VoxelMapperStudio.exe` is a portable, unsigned Windows x64 development build.
It bundles Python, Qt, the frontend, and native Bedrock LevelDB storage. It opens
the interface in a dedicated Microsoft Edge app window, with no browser tabs or
address bar; generation and local data services run in the executable. Microsoft
Edge must be installed. Python, Node.js and a compiler are not needed to **run**
the executable.

Download `VoxelMapperStudio.exe` from the GitHub release and run it directly on Windows x64. This is a portable application, not an installer. If downloading a workflow artifact ZIP instead, extract it first.
The executable extracts bundled components to the user's temporary directory on
launch; the first startup can take several seconds. Keep the accompanying notices
and SHA256 file when redistributing this development build. SmartScreen may identify
it as an unsigned/unrecognised application. No code-signing certificate is included.

Application settings, cached acquisitions and job history use the user's local
application data directory. Credentials still use the Windows credential vault;
they are never embedded in the executable or world artifacts. No API keys or
premium datasets are built into this distribution.

The packaged app can export Java 1.20.4 and Bedrock 1.20.50. Existing reconstruction
limits and inferred-material warnings still apply. A successful executable test is
not a Minecraft client import certification or a survey-accuracy guarantee.

The [archived first-build report](WINDOWS-BUILD-VALIDATION.json) describes the original executable. For a newer release, use its SHA256.txt, voxel-exe-check.json and linked Windows workflow run.

Terrain is acquired automatically for Great Britain. First use downloads about 160 MB of OS Terrain 50 data; unchanged data is reused. The source elevation resolution is 50 m, resampled into 1 m blocks. No manual elevation import is required. Saving an OS Data Hub key tests OS Maps API and selects OS Outdoor on success. The key needs OS Maps API permission; open terrain acquisition does not require a paid key.

## Build locally on Windows

Use Python 3.12 x64, Node.js 22 and an x64 Visual Studio Native Tools prompt with
the C++ desktop build tools installed:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install ./native/bedrock_storage
python -m pip install -e ".[studio]" -r packaging/requirements-windows.txt
python -m unittest discover -s tests
npm ci --prefix studio/frontend
npm run build --prefix studio/frontend
python scripts/bundle_frontend.py
python packaging/collect_licenses.py
python -m PyInstaller --noconfirm --clean packaging/VoxelMapperStudio.spec
```

Output: `dist/VoxelMapperStudio.exe`. PyInstaller must run on Windows for a Windows
build; the Linux executable is not renamed or distributed as a Windows `.exe`.
The optional Windows build workflow performs these steps on a Windows 2022 runner.
Generation itself remains local and does not require GitHub Actions.

## Offline packaged check

```powershell
$env:QT_QPA_PLATFORM = 'offscreen'
$env:QTWEBENGINE_CHROMIUM_FLAGS = '--disable-gpu --no-sandbox'
Start-Process .\dist\VoxelMapperStudio.exe -ArgumentList '--self-test', "$PWD\exe-check.json" -Wait
Get-Content exe-check.json
```

These environment flags are for the headless diagnostic only. Do not set them for
normal use; ordinary launches use the default GPU acceleration and browser sandbox.
The check launches **spawned worker processes** and generates small, explicitly
synthetic fixtures, serializes and validates both editions, and loads the bundled
Qt interface through the real QWebChannel bridge. It neither acquires location data
nor claims the diagnostic fixture represents a real place. The JSON must show both
`frozen: true` and `passed: true` before this artifact is called verified.

Actual game imports, hardware-driver coverage and code signing remain separate
release tasks. A Windows build/check report is supplied with the artifact.
