"""Export/fully check three local track views beside an immutable world copy.

Run in the isolated Bedrock runtime. Reuses the atlas exporter and native
verifier; no alternate Bedrock writer or production repair exemption.
"""
import argparse
import json
from pathlib import Path

from tools.export_raw_preview import export,sha
from tools.verify_raw_preview import verify
from voxel_mapper.bedrock_patch import extract_archive,snapshot


def export_comparison(preview,baseline,output,work,report):
    if any(p.exists() for p in [output,work,report]):raise ValueError('Fresh output, work and report paths required')
    work.mkdir(parents=True)
    previous=baseline;stages=[]
    modes=['confirmed','predictions','reconstruction']
    for mode in modes:
        packed=preview/mode
        target=output if mode==modes[-1] else work/(mode+'.mcworld')
        stages.append(export(packed,previous,target,work/(mode+'-native'),work/(mode+'-export.json'),
            layout=json.loads((packed/'layout.json').read_text()),allow_model_preview=mode!='confirmed'))
        previous=target
    # Audit all three views in the *final* deliverable, binding the view's
    # payload to the final archive receipt, not to its intermediate stage.
    checked=work/'reconstruction-native-export-check';checks=[]
    for mode,stage in zip(modes,stages):
        view_report=dict(stage,output_sha256=sha(output),output_bytes=output.stat().st_size)
        view_report['verification_scope']='This view in final three-view archive; creation-stage baseline counts remain stage-specific.'
        receipt=work/(mode+'-final-input.json');receipt.write_text(json.dumps(view_report,indent=2)+'\n')
        checks.append(verify(preview/mode,checked,receipt))
    extract_archive(baseline,work/'baseline-check')
    original=snapshot(work/'baseline-check');final=snapshot(checked)
    if any(final.get(k)!=v for k,v in original.items()):raise ValueError('An uploaded-world record changed')
    result={'schema':'native-track-comparison-v1','baseline_sha256':sha(baseline),
        'output_sha256':sha(output),'output_bytes':output.stat().st_size,
        'original_records_preserved':len(original),'original_records_changed':0,
        'added_native_records':len(final)-len(original),'added_chunks':sum(s['added_chunks'] for s in stages),
        'surface_cells_checked':sum(c['all_surface_cells_checked'] for c in checks),
        'display_point_voxels_checked':sum(c['all_display_point_voxels_checked'] for c in checks),
        'native_heightmap_columns_checked':sum(c['native_heightmap_columns_checked'] for c in checks),
        'new_nonair_blocks':sum(c['new_nonair_blocks'] for c in checks),
        'stage_exports':stages,'final_native_checks':checks,'model_inference':True,
        'production_repair':False,'minecraft_client_tested':False}
    report.write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps({k:v for k,v in result.items() if k not in ['stage_exports','final_native_checks']},indent=2))
    return result


def export_isolated(preview,output,work,report):
    """Use the existing exporter with a clean void seed; copy no park chunks."""
    import struct
    import zipfile
    import numpy as np
    import amulet
    from amulet.level.formats.leveldb_world.format import LevelDBFormat
    from amulet_nbt import IntTag,ByteTag,StringTag
    from voxel_mapper.raw_preview import BLOCKS
    from tools.verify_raw_preview import atlas_chunk_sets
    if any(p.exists()for p in [output,work,report]):raise ValueError('Fresh isolated world/work/report required')
    work.mkdir(parents=True);seed=work/'empty-seed'
    wrapper=LevelDBFormat(str(seed));wrapper.create_and_open('bedrock',(1,21,120));wrapper.close()
    (seed/'levelname.txt').write_text('Isolated track inspection seed')
    world=amulet.load_level(str(seed))
    try:
        root=world.level_wrapper.root_tag.compound;root['Generator']=IntTag(5);root['domobspawning']=ByteTag(0)
        root['FlatWorldLayers']=StringTag(json.dumps({'biome_id':1,'block_layers':[],'encoding_version':6,'preset_id':None,'structure_options':None,'world_version':'version.post_1_18'}))
        world.save()
    finally:world.close()
    archive=work/'empty-seed.mcworld'
    with zipfile.ZipFile(archive,'x',zipfile.ZIP_DEFLATED)as z:
        for p in seed.rglob('*'):
            if p.is_file():z.write(p,p.relative_to(seed))
    stage=export(preview,archive,output,work/'native',work/'export.json',
                 layout=json.loads((preview/'layout.json').read_text()),allow_model_preview=True)
    check=work/'native-export-check';verification=verify(preview,check,work/'export.json')
    chunks,markers=atlas_chunk_sets(stage);records=snapshot(check)
    if markers or any(len(k)not in(9,10)or struct.unpack('<ii',k[:8])not in chunks for k in records):
        raise ValueError('Non-extraction source chunks/global entities remain')
    a=np.load(preview/'sources.npz');h,w=a['track'].shape;view=stage['views'][0];count=0
    world=amulet.load_level(str(check))
    try:
        for cid,x,z,y,c in zip(a['point_chunk'],a['point_x'],a['point_z'],a['point_y'],a['point_colour']):
            xx=int(view['x_offset']+(int(cid)%(w//16))*16+x);zz=int(view['z_offset']+(int(cid)//(w//16))*16+z)
            b,_=world.get_version_block(xx,int(y),zz,'minecraft:overworld',('bedrock',(1,21,120)))
            if b.namespaced_name!='minecraft:'+BLOCKS[int(c)]:raise ValueError('Independent isolated track decode differs')
            count+=1
    finally:world.close()
    result={'schema':'native-isolated-track-extraction-v1','output_sha256':sha(output),'output_bytes':output.stat().st_size,
        'park_source_records_copied':0,'independent_track_block_checks':count,'native_verification':verification,
        'export':stage,'minecraft_client_tested':False,'production_repair':False,
        'policy':'Isolated reviewed/model-candidate observations and artificial map floor only; no original world modification or accepted track completion.'}
    report.write_text(json.dumps(result,indent=2)+'\n');print(json.dumps({k:v for k,v in result.items()if k not in ['export','native_verification']},indent=2));return result


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    for name in ['preview','output','work','report']:p.add_argument('--'+name,type=Path,required=True)
    p.add_argument('--baseline',type=Path)
    p.add_argument('--isolated',action='store_true',help='Export one isolated extraction view from a clean void seed')
    a=p.parse_args()
    if a.isolated:export_isolated(a.preview,a.output,a.work,a.report)
    elif a.baseline is None:p.error('--baseline required for comparison mode')
    else:export_comparison(a.preview,a.baseline,a.output,a.work,a.report)
