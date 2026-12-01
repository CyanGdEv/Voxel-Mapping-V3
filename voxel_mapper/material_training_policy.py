"""Enforce the user's active material batch; preserve obsolete artifacts as history."""
import json
from pathlib import Path

def active_policy():
    path=Path(__file__).resolve().parents[1]/'configs/material_training_policy.json'
    if not path.exists():return None
    return json.loads(path.read_text())

def validate_training_images(hashes,policy=None):
    policy=active_policy() if policy is None else policy
    if policy is None:return
    allowed=set(policy['rgb_training_source_sha256s'])
    if not hashes or not set(hashes)<=allowed:raise ValueError('Material colour training requires approved clean-image hashes from the active user batch; earlier sets and tinted annotations are excluded')

def validate_material_bundle(bundle,policy=None):
    policy=active_policy() if policy is None else policy
    if policy is None:return
    provenance=bundle.get('training_provenance',{})
    if provenance.get('batch_id')!=policy['batch_id']:raise ValueError('Material model is not from the active user batch')
    validate_training_images(provenance.get('source_image_sha256s',[]),policy)
    if provenance.get('overlays_excluded') is not True:raise ValueError('Annotation overlays must be excluded from colour features')
