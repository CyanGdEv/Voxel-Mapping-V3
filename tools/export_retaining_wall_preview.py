"""Terrain-supported retaining-wall candidates on surveyed obstructing boundaries."""
import json,zipfile
from pathlib import Path
from collections import Counter
import numpy as np
from voxel_mapper.public_evidence import sha
from voxel_mapper.bedrock_patch import extract_archive
from voxel_mapper.retaining_walls import wall_block,wall_levels,PALETTE

def prepare(cache,packed,output):
    from shapely.geometry import shape,Point
    a=np.load(packed/'sources.npz');height=a['dtm_y'];meta=json.loads((packed/'sources.json').read_text());tf=meta['grid_transform'];features=json.loads((cache/'Topography_TopographicLine.geojson').read_text())['features'];lookup={f['properties']['TOID']:f for f in features}
    plan=json.loads((cache/'structure-placement-plan.json').read_text());bridge=json.loads((cache/'bridge-connection-plan.json').read_text());excluded={(x+dx,z+dz)for x,z in bridge['all_deck_cells']for dx in range(-2,3)for dz in range(-2,3)}
    columns=[];withheld=Counter()
    for e in plan['placements']:
        if e['role']!='obstructing_boundary':continue
        x,z=e['x'],e['z']
        if (x,z)in excluded:withheld['bridge_clearance']+=1;continue
        f=lookup[e['TOID']];g=shape(f['geometry'])
        if g.geom_type=='MultiLineString':g=min(g.geoms,key=lambda line:line.distance(Point(tf[2]+x+.5,tf[5]-z-.5)))
        point=Point(tf[2]+x+.5,tf[5]-z-.5);d=g.project(point);first=g.interpolate(max(0,d-.5));last=g.interpolate(min(g.length,d+.5));dx,dz=last.x-first.x,last.y-first.y;length=np.hypot(dx,dz)
        if length<.01:continue
        samples=[]
        for sign in [-1,1]:
            east=point.x+sign*(-dz/length)*2;north=point.y+sign*(dx/length)*2;col,row=int(np.floor(east-tf[2])),int(np.floor(tf[5]-north))
            if not(0<=row<height.shape[0]and 0<=col<height.shape[1])or height[row,col]==-32768:break
            samples.append(int(height[row,col]))
        if len(samples)!=2:continue
        levels=wall_levels(*samples,explicit_retaining='retaining'in str(f['properties'].get('DescriptiveTerm','')).lower())
        if levels is None:withheld['no_bounded_terrain_step']+=1;continue
        # Keep traversable paved cells unobstructed; markers alone do not prove walls.
        if a['ground'][z,x]in (6,7,8,9,11,13):withheld['path_or_water']+=1;continue
        columns.append(dict(e,**levels,cross_section_samples=samples))
    output.write_text(json.dumps({'columns':columns,'withheld':dict(withheld),'packed_sha256':sha(packed/'sources.npz'),'line_source_sha256':sha(cache/'Topography_TopographicLine.geojson'),'palette':PALETTE,'accepted_wall_geometry':False},indent=2));print('Candidate columns',len(columns),'withheld',dict(withheld))

def export(plan,baseline,output,work):
    import amulet
    from amulet.api.block import Block
    from voxel_mapper.raw_preview import finalize_display_heightmap
    if output.exists()or work.exists():raise ValueError('Fresh derivative paths required')
    identity=sha(baseline);p=json.loads(plan.read_text());extract_archive(baseline,work);w=amulet.load_level(str(work));edits=[];chunks=set();withheld=Counter()
    try:
        for e in p['columns']:
            x,z=e['x']+2304,e['z'];marker,_=w.get_version_block(x,e['y']+1,z,'minecraft:overworld',('bedrock',(1,21,120)))
            if marker.namespaced_name!='minecraft:light_gray_wool':withheld['missing_diagnostic_marker']+=1;continue
            for y in range(e['bottom'],e['top']+1):
                old,_=w.get_version_block(x,y,z,'minecraft:overworld',('bedrock',(1,21,120)))
                if old.namespaced_name not in ('minecraft:air','minecraft:light_gray_wool'):withheld['retained_existing_geometry']+=1;continue
                name=wall_block(x,y,z);w.set_version_block(x,y,z,'minecraft:overworld',('bedrock',(1,21,120)),Block('minecraft',name));chunks.add((x//16,z//16));edits.append({'xyz':[x,y,z],'before':old.namespaced_name,'after':name,'TOID':e['TOID'],'height_basis':e['basis']})
        for cx,cz in chunks:
            c=w.get_chunk(cx,cz,'minecraft:overworld');finalize_display_heightmap(c);c.changed=True
        w.save()
    finally:w.close()
    output.parent.mkdir(parents=True,exist_ok=True)
    with zipfile.ZipFile(output,'x',compression=zipfile.ZIP_DEFLATED,compresslevel=6)as archive:
        for f in sorted(work.rglob('*')):
            if f.is_file()and not f.name.endswith('.lock'):archive.write(f,f.relative_to(work))
    check=work.with_name(work.name+'-check');extract_archive(output,check);w=amulet.load_level(str(check))
    try:
        for e in edits:
            b,_=w.get_version_block(*e['xyz'],'minecraft:overworld',('bedrock',(1,21,120)))
            if b.namespaced_name!='minecraft:'+e['after']:raise ValueError('Native material differs')
    finally:w.close()
    assert sha(baseline)==identity
    report={'edits':edits,'placed_blocks':dict(Counter(e['after']for e in edits)),'features':len({e['TOID']for e in edits}),'native_checks':len(edits),'withheld':dict(withheld),'baseline_preserved':True,'palette_weights':PALETTE,'output_sha256':sha(output),'minecraft_client_tested':False,'limitations':['Terrain difference supports a retaining-wall candidate, not verified wall classification.','Two-metre cross sections may include ordinary slopes. Heights are approximate and capped at six-metre terrain difference.','User-selected texture is a display style, not surveyed material.','Paths/water/bridge clearance and existing non-marker geometry are retained.','Two-block fallback applies only to explicit retaining-wall descriptions; generic boundaries do not receive it.']}
    output.with_suffix('.json').write_text(json.dumps(report,indent=2));print(json.dumps({k:v for k,v in report.items()if k!='edits'},indent=2))
