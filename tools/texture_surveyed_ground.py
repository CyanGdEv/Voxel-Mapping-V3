"""Apply registered user palette labels to an existing generation payload only."""
import argparse,json,shutil
from pathlib import Path
import numpy as np
from voxel_mapper.public_evidence import sha
from voxel_mapper.path_textures import apply_palette_textures
from voxel_mapper.ground_preview import BLOCKS

def prepare(base,label_file,palette_file,output):
    import rasterio
    if output.exists():raise ValueError('Fresh texture payload required')
    meta=json.loads((base/'sources.json').read_text());a=dict(np.load(base/'sources.npz'));labelmeta=json.loads(label_file.with_suffix('.json').read_text())
    if sha(base/'sources.npz')!=meta['payload_sha256']:raise ValueError('Base identity differs')
    if labelmeta.get('registration_status')!='reviewed'or labelmeta.get('target_payload_sha256')!=meta['payload_sha256']or labelmeta.get('label_namespace')!='path_palette_appearance':raise ValueError('Reviewed exact-grid appearance registration required')
    if sha(label_file)!=labelmeta.get('labels_sha256'):raise ValueError('Label identity differs')
    labels=np.load(label_file,allow_pickle=False)
    with rasterio.open(base/'surveyed-path-mask.tif')as f:
        if f.crs.to_string()!=meta['crs']or list(f.transform)[:6]!=meta['grid_transform']or f.shape!=tuple(meta['shape']):raise ValueError('Exact surveyed path registration required')
        paths=f.read(1)>0
    config=json.loads(palette_file.read_text());palettes={int(k):v for k,v in config['palettes'].items()}
    if any(name not in BLOCKS for choices in palettes.values()for name,_ in choices):raise ValueError('Palette must use supported ground-export blocks')
    names=np.array(BLOCKS,dtype=object)[a['ground']];protected=(a['ground']==BLOCKS.index('water'))
    result=apply_palette_textures(names,labels,paths,a['dtm_y'],protected,palettes)
    values=np.array([[BLOCKS.index(n)for n in row]for row in result['blocks']],dtype=np.uint8)
    changed=values!=a['ground'];a['ground']=values
    # Preserve every geometry/elevation/accepted-label array verbatim.
    shutil.copytree(base,output);np.savez_compressed(output/'sources.npz',**a)
    report={'changed_texture_cells':int(changed.sum()),'weathered_cells':int(result['procedural_weathering'].sum()),'geometry_changed':False,'accepted_training_labels_changed':False,'source_labels_sha256':sha(label_file),'palette_sha256':sha(palette_file),'evidence_kind':labelmeta.get('evidence_kind','unspecified'),'limitations':['Procedural weathering and palette weights are rendering choices.','This stage only prepares ground surfaces; native stairs/slabs/buildings must be retained by downstream shape-aware placement.']}
    meta.update(payload_sha256=sha(output/'sources.npz'),user_palette_textures=report)
    (output/'sources.json').write_text(json.dumps(meta,indent=2));(output/'texture-report.json').write_text(json.dumps(report,indent=2));return report

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    for name in ['base','label_file','palette_file','output']:p.add_argument('--'+name.replace('_','-'),type=Path,required=True)
    a=p.parse_args();print(json.dumps(prepare(a.base,a.label_file,a.palette_file,a.output),indent=2))
