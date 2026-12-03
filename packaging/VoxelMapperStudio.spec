# Build on the target operating system. PyInstaller does not cross-compile Qt.
from pathlib import Path
from PyInstaller.utils.hooks import collect_data_files, collect_dynamic_libs, collect_submodules, copy_metadata

root = Path(SPECPATH).parent
assets = root / 'voxel_mapper/studio/web'
if not (assets / 'index.html').is_file():
    raise SystemExit('Build and bundle the frontend before freezing the application')

datas = collect_data_files('voxel_mapper.studio', includes=['web/**/*', 'web/*'])
datas += collect_data_files('voxel_mapper_bedrock_storage', includes=['*.txt'])
datas += copy_metadata('keyring')
for package in ('overturemaps','duckdb','rasterio','laspy','lazrs','scikit-learn'):
    datas += copy_metadata(package)
datas += [(str(root/'configs'),'configs'), (str(root/'packaging/phase55-source.json'),'backend-provenance')]
datas += collect_data_files('rasterio')
if (root / 'build/release-licenses').is_dir():
    datas += [(str(root / 'build/release-licenses'), 'licenses')]
binaries = collect_dynamic_libs('voxel_mapper_bedrock_storage')
hiddenimports = [
    *collect_submodules('tools'), *collect_submodules('voxel_mapper'), *collect_submodules('rasterio'),
    'rasterio.sample','rasterio.vrt','rasterio._warp','scipy.spatial._ckdtree','laspy','lazrs','sklearn','cv2','duckdb','overturemaps',
    'voxel_mapper.studio.jobs', 'voxel_mapper.studio.frozen_check',
    'keyring.backends.Windows', 'keyring.backends.fail',
    'win32ctypes.pywin32.win32cred', 'win32ctypes.pywin32.win32api',
]
a = Analysis(
    [str(root / 'packaging/studio_launcher.py')], pathex=[str(root)],
    binaries=binaries, datas=datas, hiddenimports=hiddenimports,
    hookspath=[], hooksconfig={}, runtime_hooks=[],
    excludes=['tkinter','matplotlib','pandas','amulet','leveldb','amulet_nbt','pytest','PyQt5','PyQt6'],
    noarchive=False,
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz, a.scripts, a.binaries, a.datas, [],
    name='VoxelMapperStudio', debug=False, bootloader_ignore_signals=False,
    strip=False, upx=False, console=False, disable_windowed_traceback=False,
    argv_emulation=False, target_arch=None, codesign_identity=None, entitlements_file=None,
)
