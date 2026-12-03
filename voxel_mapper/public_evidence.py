"""Additional public rasters as auditable context, never material ground truth."""
import hashlib
import io
import json
import math
from pathlib import Path
import zipfile

import numpy as np


def sha(path):
    with path.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()


def clip_raster_archive(archive,bounds,crs,output,*,member_names=None):
    """Mosaic congruent native survey tiles without resampling or filling gaps.

    Conflicting overlap is rejected instead of silently choosing a survey. The
    caller must separately retain survey dates, vertical datum and licence.
    """
    import rasterio
    from rasterio.crs import CRS
    from rasterio.io import MemoryFile
    from rasterio.windows import Window,from_bounds
    if output.exists():raise ValueError('Fresh native output required')
    if len(bounds)!=4 or not all(math.isfinite(v) for v in bounds) or bounds[0]>=bounds[2] or bounds[1]>=bounds[3]:
        raise ValueError('Finite ordered crop bounds required')
    target_crs=CRS.from_user_input(crs);result=None;target_tf=None;contributors=[]
    with zipfile.ZipFile(archive) as z:
        members=[m for m in z.infolist() if m.filename.lower().endswith(('.tif','.tiff'))]
        if member_names is not None:
            if not member_names or len(set(member_names))!=len(member_names) or not set(member_names)<=set(m.filename for m in members):
                raise ValueError('Explicit existing native raster members required')
            members=[m for m in members if m.filename in member_names]
        if not members or len(members)>512 or sum(m.file_size for m in members)>512*1024**2:
            raise ValueError('Bounded survey archive required')
        for member in members:
            with MemoryFile(z.read(member)) as mem,mem.open() as src:
                if src.crs!=target_crs or src.count!=1 or src.nodata is None or src.transform.b or src.transform.d or src.transform.a<=0 or src.transform.e>=0:
                    raise ValueError('Single-band north-up native survey grid required')
                if src.dtypes[0] not in ('float32','int16','uint16','int8','uint8'):
                    raise ValueError('Survey values must be losslessly representable as float32')
                if src.scales!=(1.,) or src.offsets!=(0.,):raise ValueError('Explicitly decode scaled survey values first')
                if src.bounds.right<=bounds[0] or src.bounds.left>=bounds[2] or src.bounds.top<=bounds[1] or src.bounds.bottom>=bounds[3]:continue
                if result is None:
                    win=from_bounds(*bounds,src.transform);x,y=math.floor(win.col_off),math.floor(win.row_off)
                    w=math.ceil(win.col_off+win.width)-x;h=math.ceil(win.row_off+win.height)-y
                    if w*h>4_000_000:raise ValueError('Native crop pixel budget exceeded')
                    target_tf=src.window_transform(Window(x,y,w,h));result=np.full((h,w),np.nan,np.float32)
                relative=(~target_tf)*src.transform
                if not np.allclose([relative.a,relative.e,relative.b,relative.d],[1,1,0,0],rtol=0,atol=1e-9) or not np.allclose([relative.c,relative.f],np.round([relative.c,relative.f]),rtol=0,atol=1e-6):
                    raise ValueError('Survey tiles have noncongruent native grids')
                dx,dy=round(relative.c),round(relative.f)
                x0,y0=max(0,dx),max(0,dy);x1,y1=min(result.shape[1],dx+src.width),min(result.shape[0],dy+src.height)
                a=src.read(1,window=Window(x0-dx,y0-dy,x1-x0,y1-y0),masked=True).astype(np.float32).filled(np.nan)
                dest=result[y0:y1,x0:x1];good=np.isfinite(a);overlap=good&np.isfinite(dest)
                if np.any(dest[overlap]!=a[overlap]):raise ValueError('Conflicting native survey overlap')
                dest[good]=a[good]
                contributors.append({'member':member.filename,'valid_crop_cells':int(good.sum()),'identical_overlap_cells':int(overlap.sum())})
    if result is None or not np.isfinite(result).any():raise ValueError('No native survey coverage in crop')
    output.parent.mkdir(parents=True,exist_ok=True)
    with rasterio.open(output,'w',driver='GTiff',height=result.shape[0],width=result.shape[1],count=1,dtype='float32',crs=target_crs,transform=target_tf,nodata=np.nan,compress='deflate',predictor=3) as dst:dst.write(result,1)
    return {'archive_sha256':sha(archive),'sha256':sha(output),'contributors':contributors,'shape':list(result.shape),
            'valid_native_cells':int(np.isfinite(result).sum()),'native_resolution':list((target_tf.a,-target_tf.e)),
            'transform':list(target_tf)[:6],'crs':str(target_crs),'interpolation':'none; native mosaic; gaps remain nodata'}


def clip_cog(url,bounds,output):
    """Read only an outward-rounded native window of a public COG via GDAL."""
    import rasterio
    from rasterio.warp import transform_bounds
    from rasterio.windows import from_bounds,Window
    if not url.startswith('https://') or output.exists():raise ValueError('Public HTTPS/fresh output required')
    if len(bounds)!=4 or not all(math.isfinite(v) for v in bounds) or not (-180<=bounds[0]<bounds[2]<=180 and -90<=bounds[1]<bounds[3]<=90):
        raise ValueError('Finite WGS84 crop bounds required')
    with rasterio.Env(GDAL_HTTP_TIMEOUT=30,GDAL_HTTP_MAX_RETRY=2,GDAL_DISABLE_READDIR_ON_OPEN='EMPTY_DIR'):
        with rasterio.open(url) as src:
            if src.crs is None or src.count>4:raise ValueError('Bounded georeferenced raster required')
            b=transform_bounds(4326,src.crs,*bounds,densify_pts=21)
            win=from_bounds(*b,src.transform)
            x,y=math.floor(win.col_off),math.floor(win.row_off)
            win=Window(x,y,math.ceil(win.col_off+win.width)-x,math.ceil(win.row_off+win.height)-y)
            if win.width*win.height>1_000_000 or x<0 or y<0 or x+win.width>src.width or y+win.height>src.height:
                raise ValueError('Crop exceeds native coverage/pixel budget')
            values=src.read(window=win);profile=src.profile.copy()
            profile.update(width=values.shape[2],height=values.shape[1],transform=src.window_transform(win))
            output.parent.mkdir(parents=True,exist_ok=True)
            with rasterio.open(output,'w',**profile) as dst:dst.write(values)
            return {'path':str(output),'url':url,'sha256':sha(output),'shape':list(values.shape),
                'crs':src.crs.to_wkt(),'transform':list(profile['transform'])[:6],
                'native_window':[x,y,int(win.width),int(win.height)],'native_resolution':list(src.res),
                'nodata':src.nodata,'interpolation':'none; native window'}


def reflectance(dn,scale,offset,valid):
    if not math.isfinite(scale) or scale<=0 or not math.isfinite(offset):raise ValueError('Explicit radiometric scale/offset required')
    result=np.full(np.shape(dn),np.nan,np.float32)
    good=np.asarray(valid,bool)&np.isfinite(dn)
    result[good]=np.asarray(dn)[good]*scale+offset
    return result


def sentinel_radiometry(item,band):
    """Require the Collection-1 assets; legacy offset metadata is inconsistent.

    See Element84/earth-search issues 66/71. An item-level 'offset applied'
    flag is insufficient to safely resolve those legacy products.
    """
    if item.get('collection')!='sentinel-2-c1-l2a':
        raise ValueError('Use verified Collection-1 radiometry, not ambiguous legacy offsets')
    spec=item['assets'][band]['raster:bands'][0]
    return float(spec['scale']),float(spec['offset'])


def acquire_soil_wcs(property_name,statistic,bounds,output,*,get=None):
    """Discover an advertised SoilGrids layer and acquire native 250m cells."""
    import requests
    import xml.etree.ElementTree as ET
    from pyproj import Transformer
    import rasterio
    if get is None:get=requests.get
    if property_name not in ('clay','sand','silt','phh2o','bdod','cfvo','nitrogen','soc','ocd') or statistic not in ('mean','Q0.05','Q0.5','Q0.95'):
        raise ValueError('Reviewed SoilGrids property/statistic required')
    if output.exists():raise ValueError('Fresh native output required')
    if len(bounds)!=4 or not all(math.isfinite(v) for v in bounds) or not (-180<=bounds[0]<bounds[2]<=180 and -90<=bounds[1]<bounds[3]<=90):
        raise ValueError('Finite WGS84 crop bounds required')
    url='https://maps.isric.org/mapserv/'+property_name
    caps=get(url,params={'service':'WCS','version':'1.0.0','request':'GetCapabilities'},timeout=(10,45))
    caps.raise_for_status();tree=ET.fromstring(caps.content)
    coverage=property_name+'_0-5cm_'+statistic
    if coverage not in [e.text for e in tree.iter() if e.tag.endswith('name')]:raise ValueError('Soil coverage not currently advertised')
    t=Transformer.from_crs(4326,'ESRI:54052',always_xy=True)
    west,south,east,north=bounds
    corners=[t.transform(x,y) for x,y in [(west,south),(west,north),(east,south),(east,north)]]
    bbox=[math.floor(min(x for x,y in corners)/250)*250,math.floor(min(y for x,y in corners)/250)*250,
          math.ceil(max(x for x,y in corners)/250)*250,math.ceil(max(y for x,y in corners)/250)*250]
    if (bbox[2]-bbox[0])*(bbox[3]-bbox[1])/250**2>1_000_000:raise ValueError('Soil native cell budget exceeded')
    params={'service':'WCS','version':'1.0.0','request':'GetCoverage','coverage':coverage,'CRS':'EPSG:152160',
            'BBOX':','.join(map(str,bbox)),'resx':250,'resy':250,'format':'GEOTIFF_INT16'}
    response=get(url,params=params,timeout=(10,60));response.raise_for_status()
    data=response.content
    if len(data)>8*1024*1024 or data[:2] not in (b'II',b'MM'):raise ValueError('Expected bounded numeric soil TIFF')
    from rasterio.io import MemoryFile
    with MemoryFile(data) as mem,mem.open() as src:
        if src.count!=1 or src.crs is None or src.nodata is None or src.res!=(250,250):raise ValueError('Unexpected native soil grid')
        values=src.read(1,masked=True)
        if not values.count():raise ValueError('No soil prediction coverage')
        info={'shape':list(src.shape),'crs':src.crs.to_wkt(),'transform':list(src.transform)[:6],
              'valid_native_cells':int(values.count()),'native_resolution_m':250}
    output.parent.mkdir(parents=True,exist_ok=True);output.write_bytes(data)
    return {**info,'coverage':coverage,'url':url,'request':params,'sha256':sha(output),
            'license':'CC-BY-4.0','evidence_type':'provider_prediction','ground_truth':False,
            'lineage_family':'soilgrids2-modelled','metadata_url':'https://docs.isric.org/globaldata/soilgrids/'}


def normalised_difference(a,b,valid):
    a,b=np.asarray(a),np.asarray(b);denom=a+b
    good=np.asarray(valid,bool)&np.isfinite(a)&np.isfinite(b)&(a>=0)&(b>=0)&(denom>1e-6)
    result=np.full(a.shape,np.nan,np.float32)
    np.divide(a-b,denom,out=result,where=good)
    return result


def pack_auxiliary(dataset,catalog_path,output,*,sidecar=False):
    """Attach numeric values, validity and source-cell IDs to existing chip grids.

    The existing RGB, labels, transforms, split groups and 28-channel inputs are
    preserved. Auxiliary features require an explicitly extended future model.
    """
    import rasterio
    from affine import Affine
    from PIL import Image
    from pyproj import Transformer
    from voxel_mapper.multisource_chips import _warp,_grid
    if output.exists() or output.resolve()==dataset.resolve():raise ValueError('Fresh derivative ZIP required')
    cat=json.loads(catalog_path.read_text());root=catalog_path.parent;layers=cat['layers']
    if not 1<=len(layers)<=128:raise ValueError('Auxiliary channel budget exceeded')
    loaded=[]
    for item in layers:
        if not all(item.get(k) for k in ('id','path','sha256','license','lineage_family','units','evidence_type')):
            raise ValueError('Source identity, licence, units and evidence type required')
        if item.get('ground_truth') is not False:raise ValueError('Auxiliary context cannot become ground truth')
        if item['license'] not in ('OGL-3.0','CC-BY-4.0','CC0-1.0','ODbL-1.0','Copernicus-Sentinel','CDLA-Permissive-2.0'):
            raise ValueError('Reviewed open data licence required')
        path=root/item['path']
        if sha(path)!=item['sha256']:raise ValueError('Auxiliary raster identity differs')
        with rasterio.open(path) as src:
            if src.crs is None or src.nodata is None or src.width*src.height>4_000_000:raise ValueError('Bounded raster with nodata/CRS required')
            values=src.read(item.get('band',1),masked=True).astype(np.float32).filled(np.nan)
            loaded.append((values,src.crs,src.transform,src.width,src.height))
    output.parent.mkdir(parents=True,exist_ok=True);count=0;missing=0;valid_counts=np.zeros(len(layers),np.int64);transformers={}
    temp=output.with_suffix(output.suffix+'.tmp')
    if temp.exists():raise ValueError('Fresh intermediate path required')
    with zipfile.ZipFile(dataset) as src,zipfile.ZipFile(temp,'x',compression=zipfile.ZIP_DEFLATED) as dst:
        manifest=json.loads(src.read('manifest.json'))
        if manifest.get('auxiliary_context_schema'):raise ValueError('Use the original dataset, not an already augmented archive')
        if not sidecar:
            for name in src.namelist():
                if name!='manifest.json':dst.writestr(name,src.read(name))
        for record in manifest['samples']:
            if not record.get('georef'):
                missing+=1;continue
            label=np.asarray(Image.open(io.BytesIO(src.read(record['labels']))));h,w=label.shape
            crs,tf=_grid(record['georef'],h,w)
            values=np.full((h,w,len(layers)),np.nan,np.float32);cells=np.full((h,w,len(layers)),-1,np.int64)
            yy,xx=np.indices((h,w));e=tf.a*(xx+.5)+tf.b*(yy+.5)+tf.c;n=tf.d*(xx+.5)+tf.e*(yy+.5)+tf.f
            for j,(a,scrs,st,sw,sh) in enumerate(loaded):
                values[:,:,j]=_warp(a,scrs,st,crs,tf,(h,w),np.nan)
                key=(str(crs),str(scrs))
                if key not in transformers:transformers[key]=Transformer.from_crs(crs,scrs,always_xy=True)
                sx,sy=transformers[key].transform(e,n)
                inv=~st;ix=np.floor(inv.a*sx+inv.b*sy+inv.c).astype(np.int64);iy=np.floor(inv.d*sx+inv.e*sy+inv.f).astype(np.int64)
                good=np.isfinite(values[:,:,j])&(ix>=0)&(ix<sw)&(iy>=0)&(iy<sh)
                cells[:,:,j][good]=(iy*sw+ix)[good]
            valid=np.isfinite(values);valid_counts+=valid.sum(axis=(0,1))
            name=f'public-evidence/{count}.npz';buffer=io.BytesIO()
            np.savez_compressed(buffer,values=values,valid=valid,source_cell_ids=cells)
            dst.writestr(name,buffer.getvalue());record['auxiliary_context']=name;count+=1
        manifest['auxiliary_context_schema']='public-context-v1'
        manifest['auxiliary_context_layers']=layers
        manifest['auxiliary_catalog_sha256']=sha(catalog_path)
        manifest['source_files_included']=not sidecar
        manifest['auxiliary_source_dataset_sha256']=sha(dataset)
        manifest['auxiliary_policy']='Context only. Shared source-cell IDs/lineages are not independent validation examples. RGB/label bytes, georeferences and original split groups are preserved.'
        dst.writestr('manifest.json',json.dumps(manifest,indent=2))
    temp.replace(output)
    return {'aligned_samples':count,'missing_georeference':missing,'channels':len(layers),
            'valid_pixel_observations_per_channel':dict(zip([i['id'] for i in layers],map(int,valid_counts))),
            'output_sha256':sha(output),'input_sha256':sha(dataset),'model_trained':False}
