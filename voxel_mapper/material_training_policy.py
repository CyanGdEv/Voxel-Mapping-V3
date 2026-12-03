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

def validate_material_bundle(bundle,policy=None,*,purpose="world"):
    if purpose not in ("world","review"):raise ValueError("Explicit world or review purpose required")
    policy=active_policy() if policy is None else policy
    if policy is None:return
    provenance=bundle.get('training_provenance',{})
    if provenance.get('batch_id')!=policy['batch_id']:raise ValueError('Material model is not from the active user batch')
    validate_training_images(provenance.get('source_image_sha256s',[]),policy)
    if provenance.get('overlays_excluded') is not True:raise ValueError('Annotation overlays must be excluded from colour features')

    if purpose=='world' and policy.get('require_full_class_coverage_for_world_inference') and not {1,2,3,4}<=set(provenance.get('supported_material_classes',[])):
        raise ValueError('Partial material-class pilot cannot classify the full world')
    if purpose=='world' and policy.get('require_full_class_coverage_for_world_inference'):
        model_classes=set(map(int,getattr(bundle.get('model'),'classes_',[])))
        if not {1,2,3,4}<=model_classes:raise ValueError('Model class coverage does not support full-world material inference')
    if policy.get('require_latest_annotation_provenance'):
        allowed_annotations={r['sha256'] for r in policy['annotation_references']}
        annotations=set(provenance.get('annotation_source_sha256s',[]))
        if not annotations or not annotations<=allowed_annotations:raise ValueError('Only latest-batch annotation labels may supervise material inference')

    reviewed=set(provenance.get('review_manifest_sha256s',[]))
    if reviewed:
        approved={r['review_manifest_sha256']:r for r in policy.get('reviewed_material_sample_manifests',[])}
        payloads=set(provenance.get('review_payload_sha256s',[]))
        if not reviewed<=set(approved) or payloads!={approved[k]['feature_payload_sha256'] for k in reviewed}:
            raise ValueError('Only explicitly approved user review manifests/payloads may augment training')
