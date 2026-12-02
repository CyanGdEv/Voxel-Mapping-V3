"""Copy a completed Vite build into Python package resources before wheel creation."""
import shutil
from pathlib import Path
root=Path(__file__).resolve().parents[1]
source=root/'studio/frontend/dist'
if not (source/'index.html').exists():
    raise SystemExit('Run npm ci and npm run build in studio/frontend first')
destination=root/'voxel_mapper/studio/web'
if destination.exists():
    shutil.rmtree(destination)
shutil.copytree(source,destination)
print('Bundled frontend into',destination)
