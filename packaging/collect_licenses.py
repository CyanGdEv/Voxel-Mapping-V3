"""Collect installed-component licence notices without copying credentials/config."""
import importlib.metadata as metadata
import json
from pathlib import Path
import shutil
import sys

root=Path(__file__).resolve().parents[1]
out=root/'build/release-licenses'
out.mkdir(parents=True,exist_ok=True)
components=[]
for distribution in metadata.distributions():
    name=distribution.metadata.get('Name','unknown')
    safe=''.join(c if c.isalnum() or c in '._-' else '_' for c in name)
    notices=[]
    for entry in distribution.files or ():
        if not any(word in Path(str(entry)).name.lower() for word in ('license','licence','copying','copyright','notice')):
            continue
        source=Path(distribution.locate_file(entry))
        if not source.is_file() or source.suffix.lower() in ('.py','.pyc','.so','.dll','.pyd'):
            continue
        destination=out/safe/str(entry).replace('../','').replace('..\\','')
        destination.parent.mkdir(parents=True,exist_ok=True)
        shutil.copyfile(source,destination)
        notices.append(destination.relative_to(out).as_posix())
    components.append({'name':name,'version':distribution.version,'notice_files':notices})
for source in (root/'packaging/licenses').glob('*.txt'):
    shutil.copyfile(source,out/source.name)
python_license=Path(sys.base_prefix)/'LICENSE.txt'
if python_license.is_file():shutil.copyfile(python_license,out/'PYTHON-LICENSE.txt')
(out/'components.json').write_text(json.dumps(sorted(components,key=lambda c:c['name'].lower()),indent=2),encoding='utf-8')
(out/'README.txt').write_text('Voxel Mapper Studio development build — third-party notices\n\nQt/PySide6 is dynamically bundled under its applicable open-source terms, including LGPL v3.\nQt source and licensing: https://www.qt.io/licensing/ and https://download.qt.io/official_releases/qt/6.8/6.8.3/submodules/\nPySide source: https://code.qt.io/cgit/pyside/pyside-setup.git/?h=6.8.3\nQt WebEngine includes Chromium notices accessible through its resources.\nFrontend library and font notices are also in the bundled web/THIRD-PARTY-NOTICES.txt.\nNative Bedrock storage includes BSD LevelDB and zlib notices.\ncomponents.json inventories the Python build environment; not every listed build tool is part of the frozen application.\nThis development build is unsigned. It is not a Minecraft game client or a full release certification.\n',encoding='utf-8')
print('Collected notices into',out)
