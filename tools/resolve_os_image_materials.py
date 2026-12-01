"""Classify registered aerial paving, complete OS polygon textures, retain geometry."""
import numpy as np
from tools.train_screenshot_palette import predict_palette
from tools.train_aerial_semantic_gate import predict_context
from voxel_mapper.polygon_palette_completion import complete_polygon_palette
from voxel_mapper.path_palette_recipes import rendering_palettes
from voxel_mapper.path_textures import apply_palette_textures

def resolve(rgb,polygon_ids,ground,height,barriers,material_model,*,semantic_model=None,occluded=None,connections=(),pixel_size_m=1.,minimum_probability=.65):
    """Inputs must already share a verified geospatial grid; this does not register images."""
    from voxel_mapper.material_training_policy import validate_material_bundle
    validate_material_bundle(material_model)
    if semantic_model is not None:validate_material_bundle(semantic_model)
    ids=np.asarray(polygon_ids);mask=(ids>0)&~np.asarray(barriers,bool);hidden=np.zeros(ids.shape,bool) if occluded is None else np.asarray(occluded,bool)
    if semantic_model is not None:
        if semantic_model.get('namespace')!='aerial_semantic_context':raise ValueError('Semantic context namespace required')
        context=predict_context(semantic_model,rgb,minimum_probability=minimum_probability);excluded=context['semantic_exclusion'];hidden=hidden|(context['semantic_labels']==3)
    else:excluded=hidden
    predictions=predict_palette(material_model,rgb,mask,minimum_probability=minimum_probability,semantic_exclusion=excluded|hidden)
    completion=complete_polygon_palette(predictions['palette_labels'],ids,occluded=hidden,connections=connections,pixel_size_m=pixel_size_m)
    rendered=apply_palette_textures(ground,completion['render_groups'],mask,height,barriers,rendering_palettes())
    return {**completion,'observed_appearance':predictions['palette_labels'],'uncalibrated_material_probability':predictions['uncalibrated_probability'],'blocks':rendered['blocks'],'geometry_changed':False,'training_labels_unchanged':True,'notes':'Visible predictions are model appearance evidence, not verified physical material; inferred fills are not training labels.'}
