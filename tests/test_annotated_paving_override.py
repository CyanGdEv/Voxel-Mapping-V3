import json
import cv2
import numpy as np
from tools.restore_annotated_paving import prepare, weathered_choice


def test_explicit_weathered_label_only_changes_previous_full_ground(tmp_path):
    rgb=np.zeros((1000,450,3),np.uint8)
    rgb[440:480,150:190]=[160,100,190]
    annotation=tmp_path/'annotation.png';cv2.imwrite(str(annotation),cv2.cvtColor(rgb,cv2.COLOR_RGB2BGR))
    registration=tmp_path/'registration.json';registration.write_text(json.dumps({'homography_annotation_to_grid':np.eye(3).tolist()}))
    prior=tmp_path/'prior.json';prior.write_text(json.dumps({'edits':[
        {'xyz':[2464,70,450],'shape':'full','after':'minecraft:brick_block'},
        {'xyz':[2464,71,450],'shape':'slab','after':'minecraft:brick_slab'},
        {'xyz':[2504,70,450],'shape':'full','after':'minecraft:brick_block'}]}))
    out=tmp_path/'plan.json';prepare(annotation,registration,prior,out)
    edits=json.loads(out.read_text())['edits']
    assert len(edits)==1
    assert edits[0]['xyz']==[2464,70,450]
    assert edits[0]['before']=='minecraft:brick_block'
    assert edits[0]['after']==weathered_choice(2464,450)
