"""Initial budgets for the full backend, preserving every existing user's caps."""
import json
from pathlib import Path
from .acquisition import DEFAULTS

def load(root):
    root=Path(root);path=root/'settings.json'
    if path.exists():return {**DEFAULTS,**json.loads(path.read_text())}
    # A previous installation's effective limits remain unchanged too.
    if (root/'cache/usage.sqlite').exists():return dict(DEFAULTS)
    # The legacy 20-request default cannot acquire the full mandatory source set.
    return {**DEFAULTS,'generation':100,'daily':500,'monthly':2000}
