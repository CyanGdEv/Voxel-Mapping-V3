"""Measure scoped observed RGB from reviewed, registered paving; no material inference."""
import argparse
from collections import defaultdict
import io
import json
from pathlib import Path
import zipfile
import numpy as np
from PIL import Image
from affine import Affine
from shapely.geometry import Point,shape
from shapely.strtree import STRtree
from voxel_mapper.public_evidence import sha


def collect_cells(archive):
    cells={};conflicts=set()
    with zipfile.ZipFile(archive) as z:
        manifest=json.loads(z.read('manifest.json'))
        for sample in manifest['samples']:
            geo=sample['georef']
            if geo['crs']!='EPSG:27700':raise ValueError('BNG registration required')
            tf=Affine(*geo['transform'])
            if abs(tf.determinant)<1e-12:raise ValueError('Singular registration')
            rgb=np.array(Image.open(io.BytesIO(z.read(sample['image']))).convert('RGB'))
            labels=np.array(Image.open(io.BytesIO(z.read(sample['labels']))))
            if labels.shape!=rgb.shape[:2]:raise ValueError('RGB/label shape mismatch')
            for row,col in zip(*np.where(np.isin(labels,[5,6,7,8,9]))):
                x,y=tf*(float(col)+.5,float(row)+.5)
                key=(sample['source_group'],round(x,6),round(y,6))
                value=(int(labels[row,col]),tuple(map(int,rgb[row,col])))
                if key in cells and cells[key]!=value:conflicts.add(key)
                cells[key]=value
    return {k:v for k,v in cells.items()if k not in conflicts},len(conflicts)


def audit(archive,survey,output):
    if output.exists():raise ValueError('Fresh output required')
    cells,conflicts=collect_cells(archive)
    data=json.loads(survey.read_text())
    if data.get('crs',{}).get('properties',{}).get('name')!='EPSG:27700':raise ValueError('Survey BNG required')
    features=data['features'];geometries=[shape(f['geometry']) for f in features];tree=STRtree(geometries)
    groups=defaultdict(list)
    for (lineage,x,y),(label,rgb) in cells.items():
        point=Point(x,y)
        for index in tree.query(point):
            if geometries[int(index)].covers(point):groups[(int(index),label,lineage)].append(rgb)
    rows=[]
    for (index,label,lineage),values in sorted(groups.items()):
        a=np.asarray(values);median=np.median(a,axis=0)
        rows.append({'TOID':features[index]['properties']['TOID'],'reviewed_label':label,'source_group':lineage,
            'unique_source_pixel_centres':len(a),'median_observed_rgb':median.tolist(),
            'p10_observed_rgb':np.percentile(a,10,axis=0).tolist(),'p90_observed_rgb':np.percentile(a,90,axis=0).tolist(),
            'scope':'reviewed pixel centres only','whole_polygon_colour_verified':False})
    report={'schema':'reviewed-path-observed-colour-v1','archive_sha256':sha(archive),'survey_sha256':sha(survey),
        'unique_reviewed_paving_pixel_centres':len(cells),'conflicting_duplicate_centres_withheld':conflicts,
        'polygons_with_observed_colour':len({r['TOID']for r in rows}),'observations':rows,
        'limitations':['Uncalibrated image RGB, not physical reflectance or a material identity.','Shadows, wetness, weathering and camera processing remain in observations.','No extrapolation beyond reviewed patches; no whole-polygon assignment.','Same-source overlaps deduplicated; different sources are not claimed independent.','Image capture date/licence require upstream verification before redistribution.'],
        'new_training_labels':0,'world_blocks_changed':0}
    output.mkdir(parents=True);output.chmod(0o700)
    p=output/'report.json';p.write_text(json.dumps(report,indent=2));p.chmod(0o600)
    return report

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    for name in ('archive','survey','output'):parser.add_argument('--'+name,type=Path,required=True)
    args=parser.parse_args();r=audit(args.archive,args.survey,args.output)
    print(json.dumps({k:v for k,v in r.items()if k!='observations'},indent=2))
