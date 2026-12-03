"""Initial budgets for the full backend, preserving every existing user's caps."""
import json
import os
from pathlib import Path
from .acquisition import DEFAULTS

def load(root):
    root=Path(root);path=root/'settings.json'
    if path.exists():return {**DEFAULTS,**json.loads(path.read_text())}
    # A previous installation's effective limits remain unchanged too.
    values=dict(DEFAULTS) if (root/'cache/usage.sqlite').exists() else {**DEFAULTS,'generation':100,'daily':500,'monthly':2000}
    # Persist the initial/migrated limits before the first request creates usage.sqlite.
    root.mkdir(parents=True,exist_ok=True)
    temporary=path.with_suffix('.tmp');temporary.write_text(json.dumps(values,indent=2));os.replace(temporary,path)
    return values
