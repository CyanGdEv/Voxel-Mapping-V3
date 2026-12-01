"""Half-height caps on existing inferred retaining-wall preview only."""
import json,zipfile
from pathlib import Path
from collections import Counter
from voxel_mapper.retaining_walls import cap_slab
from voxel_mapper.public_evidence import sha
from voxel_mapper.bedrock_patch import extract_archive

def prepare(wall_report,wall_plan,dtm,output):
    import rasterio,numpy as np
    r=json.loads(wall_report.read_text());p=json.loads(wall_plan.read_text());columns={(e['x']+2304,e['z']):e for e in p['columns']};edits=[]
    with rasterio.open(dtm)as f:
        a=f.read(1,masked=True)-98
        for e in r['edits']:
            x,y,z=e['xyz'];c=columns[(x,z)]
            if y!=c['top']:continue
            # Local upper-bank height samples at the same integer contour.
            block=a[max(0,z-2):z+3,max(0,x-2304-2):x-2304+3];values=block.compressed();values=values[np.floor(values)==max(c['cross_section_samples'])]
            if not len(values):continue
            fraction=float(np.median(values)%1);slab=cap_slab(e['after'],fraction)
            if slab:edits.append(dict(e,slab=slab,terrain_fraction=fraction))
    output.write_text(json.dumps({'edits':edits,'dtm_sha256':sha(dtm),'wall_report_sha256':sha(wall_report),'basis':'Cosmetic half-block caps from median fractional upper-bank contour in 5x5m neighbourhood; not surveyed wall tops.','cracked_slab_fallback':'stone_brick_slab'},indent=2));print('Slab caps planned',len(edits))

def export(plan,baseline,output,work):
    import amulet
    from amulet.api.block import Block
    from amulet_nbt import StringTag
    from voxel_mapper.raw_preview import finalize_display_heightmap
    if output.exists()or work.exists():raise ValueError('Fresh output paths required')
    p=json.loads(plan.read_text());identity=sha(baseline);extract_archive(baseline,work);w=amulet.load_level(str(work));chunks=set()
    try:
        for e in p['edits']:
            x,y,z=e['xyz'];old,_=w.get_version_block(x,y,z,'minecraft:overworld',('bedrock',(1,21,120)))
            if old.namespaced_name!='minecraft:'+e['after']:raise ValueError('Existing wall differs')
            above,_=w.get_version_block(x,y+1,z,'minecraft:overworld',('bedrock',(1,21,120)))
            if above.namespaced_name!='minecraft:air':raise ValueError('Cap not exposed')
            w.set_version_block(x,y,z,'minecraft:overworld',('bedrock',(1,21,120)),Block('minecraft',e['slab'],{'minecraft:vertical_half':StringTag('bottom')}));chunks.add((x//16,z//16))
        for cx,cz in chunks:
            c=w.get_chunk(cx,cz,'minecraft:overworld');finalize_display_heightmap(c);c.changed=True
        w.save()
    finally:w.close()
    with zipfile.ZipFile(output,'x',compression=zipfile.ZIP_DEFLATED,compresslevel=6)as archive:
        for f in sorted(work.rglob('*')):
            if f.is_file()and not f.name.endswith('.lock'):archive.write(f,f.relative_to(work))
    check=work.with_name(work.name+'-check');extract_archive(output,check);w=amulet.load_level(str(check))
    try:
        for e in p['edits']:
            b,_=w.get_version_block(*e['xyz'],'minecraft:overworld',('bedrock',(1,21,120)))
            if b.namespaced_name!='minecraft:'+e['slab']or b.properties.get('minecraft:vertical_half')!=StringTag('bottom'):raise ValueError('Slab shape/state differs')
    finally:w.close()
    assert sha(baseline)==identity
    report=dict(p,slab_counts=dict(Counter(e['slab']for e in p['edits'])),verified_bottom_slabs=len(p['edits']),baseline_preserved=True,output_sha256=sha(output),minecraft_client_tested=False)
    output.with_suffix('.json').write_text(json.dumps(report,indent=2));print(report['slab_counts'])
