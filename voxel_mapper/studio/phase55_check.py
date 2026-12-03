"""Synthetic 1 m DTM/DSM diagnostic through unchanged Phase 55 reconstruction."""
import json
from pathlib import Path

def check(root,real_ea=False):
    import numpy as np
    import rasterio
    from rasterio.transform import from_origin
    from tools.generate_surveyed_park import prepare
    from .phase55_native import export
    root=Path(root);source=root/'source';source.mkdir(parents=True)
    bounds=[407200,343200,407232,343232];tf=from_origin(bounds[0],bounds[3],1,1)
    z,x=np.indices((32,32));dtm=(100+x*.1+z*.05).astype('float32');dsm=dtm.copy();dsm[8:16,8:16]+=8
    receipts={}
    if real_ea:
        from tools.build_public_park import elevation
        receipts={'dtm':elevation(bounds,source,False),'dsm':elevation(bounds,source,True)}
    else:
        for name,array in [('ea-dtm.tif',dtm),('ea-dsm.tif',dsm)]:
            with rasterio.open(source/name,'w',driver='GTiff',width=32,height=32,count=1,dtype='float32',crs='EPSG:27700',transform=tf,nodata=-9999) as ds:ds.write(array,1)
    osdir=source/'os';osdir.mkdir()
    def polygon(x0,y0,x1,y1,group,toid):return {'type':'Feature','geometry':{'type':'Polygon','coordinates':[[[x0,y0],[x1,y0],[x1,y1],[x0,y1],[x0,y0]]]},'properties':{'TOID':toid,'DescriptiveGroup':group,'Make':'Manmade'}}
    areas=[polygon(407200,343200,407232,343204,'Path','synthetic-path'),polygon(407208,343216,407216,343224,'Building','synthetic-building')]
    for suffix,features in [('Area',areas),('Line',[]),('Point',[])]:
        (osdir/f'Topography_Topographic{suffix}.geojson').write_text(json.dumps({'type':'FeatureCollection','features':features}))
    (osdir/'acquisition-report.json').write_text(json.dumps({'layers':[{'complete':True}]}))
    config={'park':'Synthetic backend diagnostic','bounds_bng':bounds,'geometry_source':'OS','trees':{'enabled':False},'forest_generation':{'enabled':False},'building_material_styles':False}
    (source/'config.json').write_text(json.dumps(config))
    packed=root/'packed';meta=prepare(source,packed)
    assert meta['grid_transform']==[1,0,407200,0,-1,343232] and meta['shape']==[32,32]
    if not real_ea:assert meta['counts']['roof_cells']>0,'DSM roof path was not exercised'
    report=export(packed,root/'backend.mcworld',root/'native',chunk_workers=2)
    assert report['archive_roundtrip_passed'] and report['full_volume_voxels_checked']>0
    return {'passed':True,'fixture':'Real EA 1m DTM/DSM with synthetic test geometry; not a real-world geometry accuracy claim' if real_ea else 'Synthetic 1m DTM/DSM and geometry; not real-world accuracy evidence','ea_receipts':receipts,'source_commit':'2c1762e70d0caeb4236ba0eeb7b3f004b21f4ed7','chunks':report['chunks'],'blocks':report['blocks'],'roof_cells':meta['counts']['roof_cells'],'full_volume_voxels_checked':report['full_volume_voxels_checked']}
