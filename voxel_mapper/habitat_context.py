"""Acquire bounded Natural England habitat context for material variation."""
from __future__ import annotations
import hashlib,json
from pathlib import Path
import requests
import numpy as np
from shapely.geometry import box

PHI_URL='https://environment.data.gov.uk/geoservices/datasets/92b43165-0dd0-4e69-a712-1e49bb5aa0d0/ogc/features/v1/collections/Priority_Habitat_Inventory_England/items'
LIVING_URL='https://services.arcgis.com/JJzESW51TqeY9uat/arcgis/rest/services/Living_England_2022_2023/FeatureServer/2/query'
SOURCES={
 'priority':{'id':'natural-england-priority-habitats','url':PHI_URL,'attribution':'© Natural England copyright. Contains OS data © Crown copyright and database right','licence':'Open Government Licence v3.0 with dataset-specific third-party terms'},
 'living':{'id':'natural-england-living-england','url':LIVING_URL,'attribution':'© Natural England 2024; contains third-party data. See Natural England Living England attribution and OGL v3.0 terms','licence':'Open Government Licence v3.0; source attribution retained'},
 'priority_rivers':{'id':'natural-england-priority-river-habitat','url':'https://environment.data.gov.uk/geoservices/datasets/39c267c0-5014-4e34-85f8-2318c4c74787/ogc/features/v1/collections','attribution':'© Natural England copyright. Contains OS data © Crown copyright and database right','licence':'Open Government Licence v3.0'}
}

def _cache(cache,name,bounds,fetch):
 cache=Path(cache);cache.mkdir(parents=True,exist_ok=True)
 ident=json.dumps([SOURCES[name]['id'],[round(float(v),2) for v in bounds]],separators=(',',':'))
 key=hashlib.sha256(ident.encode()).hexdigest();target=cache/(key+'.geojson');receipt=cache/(key+'.json')
 if target.exists() and receipt.exists():
  row=json.loads(receipt.read_text());data=target.read_bytes()
  if hashlib.sha256(data).hexdigest()==row.get('sha256'):return json.loads(data),row
 data,row=fetch();digest=hashlib.sha256(data).hexdigest();temp=target.with_suffix('.partial');temp.write_bytes(data);temp.replace(target)
 row.update(status='available',source=SOURCES[name],sha256=digest,path=target.name,bounds_bng=list(bounds))
 receipt.write_text(json.dumps(row,indent=2));return json.loads(data),row

def _collect(name,bounds,cache,transport=None):
 x0,y0,x1,y1=bounds;extent=box(*bounds);get=transport.get if transport is not None else requests.get
 def fetch():
  features=[];offset=0;limit=500;seen=set()
  for _ in range(20):
   if name in ('priority','priority_rivers'):
    collection='Priority_Habitat_Inventory_England' if name=='priority' else 'Priority_River_Habitat_-_Rivers_England'
    endpoint=SOURCES[name]['url'].rsplit('/collections',1)[0]+'/collections/'+collection+'/items'
    params={'bbox':','.join(map(str,bounds)),'bbox-crs':'http://www.opengis.net/def/crs/EPSG/0/27700','crs':'http://www.opengis.net/def/crs/EPSG/0/27700','limit':limit,'offset':offset,'f':'json'}
   else:
    params={'geometry':f'{x0},{y0},{x1},{y1}','geometryType':'esriGeometryEnvelope','inSR':27700,'spatialRel':'esriSpatialRelIntersects','outSR':27700,'outFields':'Prmry_H,Relblty,Mdl_Hbs,Mdl_Prb,SegID','returnGeometry':'true','f':'geojson','resultRecordCount':limit,'resultOffset':offset}
    endpoint=SOURCES[name]['url']
   response=get(endpoint,params=params,timeout=(10,40));response.raise_for_status()
   if len(response.content)>20_000_000:raise ValueError('Habitat response exceeded byte budget')
   payload=response.json();rows=payload.get('features',[])
   if not isinstance(rows,list):raise ValueError('Habitat API returned no features list')
   if payload.get('exceededTransferLimit') and len(rows)<limit:raise ValueError('Habitat service reported incomplete page')
   for feature in rows:
    ident=str(feature.get('id') or feature.get('properties',{}).get('uid') or feature.get('properties',{}).get('SegID') or '')
    if not ident:raise ValueError('Habitat API returned a feature without a stable identity')
    if ident in seen:raise ValueError('Habitat API pagination repeated a feature ID')
    seen.add(ident)
    if not feature.get('geometry'):continue
    from shapely.geometry import shape,mapping
    geom=shape(feature['geometry'])
    if not geom.is_valid or geom.is_empty or not geom.intersects(extent):continue
    clipped=geom.intersection(extent)
    if clipped.is_empty:continue
    feature['geometry']=mapping(clipped);features.append(feature)
   if len(rows)<limit:break
   offset+=len(rows)
  else:raise ValueError('Habitat pagination budget exceeded')
  if not features:raise ValueError('No habitat polygons intersect this area')
  data=json.dumps({'type':'FeatureCollection','features':features},separators=(',',':')).encode()
  return data,{'feature_count':len(features),'release':'Sept_26' if name=='priority' else '2022-2023' if name=='living' else '2025-07','crs':'EPSG:27700','resolution':'polygon/MMU evidence, not 1 m classification'}
 return _cache(cache,name,bounds,fetch)

def acquire(bounds,source,cache,transport=None):
 root=Path(source)/'habitat-context';root.mkdir(parents=True,exist_ok=True)
 rows={}
 for name,report_name in (('priority','priority-habitat-report.json'),('living','living-england-report.json'),('priority_rivers','priority-rivers-report.json')):
  try:
   data,receipt=_collect(name,bounds,cache,transport)
   path=root/(name+'.geojson');path.write_bytes(json.dumps(data,separators=(',',':')).encode())
   receipt={**receipt,'path':path.name};rows[name]=receipt
  except Exception as exc:
   rows[name]={'status':'unavailable','source':SOURCES[name],'reason':type(exc).__name__}
  (root/report_name).write_text(json.dumps(rows[name],indent=2))
 return rows

def _categorical_rasterize(features,bounds,width,height,*,field,classes,crs='EPSG:27700'):
 import rasterio
 from rasterio.features import rasterize
 from rasterio.transform import from_bounds
 from shapely.geometry import shape
 extent=box(*bounds);values=np.zeros((height,width),np.uint8);conflict=np.zeros((height,width),bool);transform=from_bounds(*bounds,width,height)
 rows=[]
 for feature in features:
  props=feature.get('properties',{});key=str(props.get(field,'')).strip().lower();code=classes.get(key)
  if code is None:continue
  geom=shape(feature['geometry'])
  if geom.is_valid and not geom.is_empty and geom.geom_type in ('Polygon','MultiPolygon') and geom.intersects(extent):rows.append((geom,code))
 # Process one category at a time; overlapping distinct classes are withheld.
 for _,code in rows:
  mask=rasterize([(g,1) for g,c in rows if c==code],out_shape=values.shape,transform=transform,fill=0,dtype='uint8',all_touched=False).astype(bool)
  hit=(values!=0)&mask&(values!=code);conflict|=hit;values[mask&~conflict]=code
 values[conflict]=0
 return values

def acquire_vegetation(bounds,source,cache=None):
 """Crop the EA Vegetation Object Model to BNG AOI; retain only canopy codes."""
 from voxel_mapper.public_evidence import sha
 import rasterio
 root=Path(source)/'habitat-context';root.mkdir(parents=True,exist_ok=True)
 report_path=root/'vegetation-report.json';output=root/'vegetation.tif'
 report={'status':'unavailable','source':{'id':'ea-vegetation-object-model','url':'https://environment.data.gov.uk/dataset/ecae3bef-1e1d-4051-887b-9dc613c928ec','licence':'Open Government Licence','attribution':'© Environment Agency copyright and/or database right 2022'},'reason':'not_acquired'}
 try:
  # Dataset tiles are discoverable on the same EA catalogue API used by the
  # terrain path; inspect the official service rather than guessing code labels.
  from voxel_mapper.survey import BASE
  ring=[[bounds[0],bounds[1]],[bounds[2],bounds[1]],[bounds[2],bounds[3]],[bounds[0],bounds[3]],[bounds[0],bounds[1]]]
  search=requests.post(BASE+'/search',json={'intersects':{'type':'Polygon','coordinates':[ring]}},headers={'User-Agent':'VoxelMapper/3','Content-Type':'application/geo+json'},timeout=(10,45));search.raise_for_status()
  rows=search.json().get('results',[])
  candidates=[row for row in rows if 'vegetation' in str(row.get('product',{}).get('id','')).lower() and row.get('uri')]
  if not candidates:raise ValueError('No EA vegetation-object tiles cover this area')
  row=candidates[0];url=row['uri']
  image=requests.get(url,headers={'User-Agent':'VoxelMapper/3'},stream=True,timeout=(10,60));image.raise_for_status()
  content=bytearray()
  for chunk in image.iter_content(65536):
   content.extend(chunk)
   if len(content)>256*1024*1024:raise ValueError('EA vegetation archive exceeds size budget')
  image.close()
  import tempfile
  with tempfile.TemporaryDirectory(dir=root) as tmp:
   archive=Path(tmp)/'vegetation.zip';archive.write_bytes(content)
   from zipfile import ZipFile
   with ZipFile(archive) as zf:
    rasters=[n for n in zf.namelist() if n.lower().endswith(('.tif','.tiff'))]
    if len(rasters)!=1:raise ValueError('Unexpected EA vegetation tile archive contents')
    with rasterio.io.MemoryFile(zf.read(rasters[0])) as mem,mem.open() as ds:
     if ds.crs is None or ds.crs.to_epsg()!=27700 or ds.count!=1:raise ValueError('Unexpected EA vegetation tile grid')
     array=ds.read(1);transform=ds.transform;profile=ds.profile.copy()
   if not np.issubdtype(array.dtype,np.integer):raise ValueError('EA vegetation object raster must be categorical')
   output.parent.mkdir(parents=True,exist_ok=True);profile.update(compress='deflate',nodata=0)
   with rasterio.open(output,'w',**profile) as dst:dst.write(array,1)
  report.update(status='available',path=output.name,sha256=sha(output),bounds_bng=list(bounds),crs='EPSG:27700',shape=list(array.shape),transform=list(transform)[:6],tile=row.get('tile',{}).get('id'),year=row.get('year',{}).get('id'),method='Provider categorical raster tile retained with source geometry; category legend pending authoritative metadata. No individual tree positions are inferred.')
 except Exception as exc:report.update(reason=type(exc).__name__)
 report_path.write_text(json.dumps(report,indent=2));return report

def crop_vegetation(source,packed):
 """Preserve EA vegetation classes as provenance only until official legend is verified."""
 from voxel_mapper.public_evidence import sha
 import rasterio
 from rasterio.transform import from_bounds
 from rasterio.warp import Resampling,reproject
 source,packed=Path(source),Path(packed);receipt_path=source/'habitat-context'/'vegetation-report.json'
 if not receipt_path.exists():return {'status':'not_acquired','applied_cells':0}
 receipt=json.loads(receipt_path.read_text())
 if receipt.get('status')!='available':return {'status':receipt.get('status'),'applied_cells':0,'reason':receipt.get('reason')}
 raster=source/'habitat-context'/receipt['path']
 if sha(raster)!=receipt.get('sha256'):raise ValueError('EA vegetation raster checksum mismatch')
 meta=json.loads((packed/'park.json').read_text());h,w=meta['shape']
 target=np.full((h,w),0,np.uint8);transform=from_bounds(*meta['bounds_bng'],w,h)
 with rasterio.open(raster) as ds:
  if ds.crs is None or ds.crs.to_epsg()!=27700 or ds.count!=1 or not np.issubdtype(np.dtype(ds.dtypes[0]),np.integer):raise ValueError('Unexpected EA vegetation raster')
  reproject(rasterio.band(ds,1),target,src_transform=ds.transform,src_crs=ds.crs,src_nodata=ds.nodata,dst_transform=transform,dst_crs='EPSG:27700',dst_nodata=0,resampling=Resampling.nearest)
 with np.load(packed/'park.npz',allow_pickle=False) as archive:arrays={k:archive[k].copy() for k in archive.files}
 arrays['ea_vegetation_class']=target;np.savez_compressed(packed/'park.npz',**arrays)
 meta['payload_sha256']=sha(packed/'park.npz');report={'status':'retained_context_only','applied_cells':int(np.count_nonzero(target)),'source_sha256':receipt['sha256'],'attribution':receipt['source']['attribution'],'reason':'No validated category-to-Minecraft material mapping is applied until the official class legend is acquired.'}
 meta['ea_vegetation_context']=report;(packed/'park.json').write_text(json.dumps(meta,indent=2));return report

def rasterize_habitats(source,packed):
 """Rasterize mapped habitat polygons using explicit provider class fields."""
 from voxel_mapper.public_evidence import sha
 from tools.generate_surveyed_park import ID
 import rasterio
 from rasterio.transform import from_bounds
 from shapely.geometry import shape
 source,packed=Path(source),Path(packed);meta=json.loads((packed/'park.json').read_text());h,w=meta['shape']
 with np.load(packed/'park.npz',allow_pickle=False) as archive:arrays={k:archive[k].copy() for k in archive.files}
 masks={};source_rows={}
 for name,report_name,classes,field in (
  ('priority','priority-habitat-report.json',{ 'blanket bog':1,'lowland raised bog':2,'lowland fens':3,'upland flushes, fens & swamps':3,'lowland heathland':4,'upland heathland':4,'mountain heath & willow scrub':4,'lowland meadows':5,'lowland calcareous grassland':5,'lowland dry acid grassland':5,'upland calcareous grassland':5,'upland hay meadows':5,'coastal & floodplain grazing marsh':6,'purple moor grass & rush pastures':6,'reedbeds':7,'deciduous woodland':8,'traditional orchards':9,'calaminarian grassland':10},'mainhabs'),
  ('living','living-england-report.json',{'bog':1,'fen, marsh and swamp':3,'dwarf shrub heath':4,'unimproved grassland':5,'improved and semi-improved grassland':5,'coastal saltmarsh':6,'broadleaved, mixed and yew woodland':8,'coniferous woodland':8,'scrub':11,'bracken':12,'bare ground':13,'bare sand':13,'coastal sand dunes':13},'Prmry_H')):
  receipt_path=source/'habitat-context'/report_name
  if not receipt_path.exists():continue
  receipt=json.loads(receipt_path.read_text())
  if receipt.get('status')!='available':continue
  path=source/'habitat-context'/receipt['path']
  if sha(path)!=receipt.get('sha256'):raise ValueError(f'{name} habitat checksum mismatch')
  fc=json.loads(path.read_text());vals=_categorical_rasterize(fc['features'],meta['bounds_bng'],w,h,field=field,classes=classes)
  masks[name]=vals;source_rows[name]={'release':receipt.get('release'),'features':receipt.get('feature_count'),'sha256':receipt['sha256'],'attribution':receipt['source']['attribution']}
 if not masks:return {'status':'not_acquired','priority_cells':0,'living_cells':0}
 river_receipt=source/'habitat-context'/'priority-rivers-report.json';river_count=0
 if river_receipt.exists():
  rrow=json.loads(river_receipt.read_text())
  if rrow.get('status')=='available':
   rpath=source/'habitat-context'/rrow['path']
   if sha(rpath)!=rrow.get('sha256'):raise ValueError('Priority river habitat checksum mismatch')
   rfc=json.loads(rpath.read_text());river_count=len(rfc.get('features',[]));source_rows['priority_rivers']={'features':river_count,'sha256':rrow['sha256'],'attribution':rrow['source']['attribution'],'role':'habitat naturalness only'}
 priority=masks.get('priority',np.zeros((h,w),np.uint8));living=masks.get('living',np.zeros((h,w),np.uint8))
 ground=arrays['ground_y'];materials=arrays['ground_material'];surface=arrays['surface_classes'];natural=(surface==0)&np.isin(materials,[ID['grass_block'],ID['dirt'],ID['coarse_dirt'],ID['dirt_with_roots']])
 # Priority map has precedence over both Living England and OS/Sentinel broad
 # material variation; it remains context only and cannot change water shape.
 validp=(priority>0)&natural;validl=(living>0)&natural&~validp
 z,x=np.indices((h,w));rng=((x.astype(np.int64)*73856093)^(z.astype(np.int64)*19349663)^0x62E1)%100
 # Distinct but modest palettes for peat/bog, wetland, heath, grass, woodland,
 # orchard/scrub, bracken and bare/sand. All plant placement is a Minecraft
 # rendering choice, never an individual surveyed plant position.
 for classes,active in ((priority,validp),(living,validl)):
  bog=np.isin(classes,[1,2])&active;wet=(classes==3)&active;heath=(classes==4)&active;grass=(classes==5)&active;marsh=(classes==6)&active;reed=(classes==7)&active;wood=(classes==8)&active;orchard=(classes==9)&active;rockgrass=(classes==10)&active;scrub=(classes==11)&active;bracken=(classes==12)&active;bare=(classes==13)&active
  materials[bog&(rng<30)]=ID['dirt_with_roots'];materials[bog&(rng>=30)&(rng<48)]=ID['coarse_dirt']
  materials[wet&(rng<26)]=ID['dirt_with_roots'];materials[wet&(rng>=26)&(rng<42)]=ID['coarse_dirt']
  materials[heath&(rng<24)]=ID['coarse_dirt'];materials[heath&(rng>=24)&(rng<37)]=ID['dirt_with_roots']
  materials[grass&(rng<12)]=ID['dirt_with_roots'];materials[marsh&(rng<24)]=ID['dirt_with_roots'];materials[reed&(rng<35)]=ID['coarse_dirt']
  materials[wood&(rng<17)]=ID['dirt_with_roots'];materials[orchard&(rng<12)]=ID['dirt_with_roots'];materials[scrub&(rng<20)]=ID['coarse_dirt'];materials[bracken&(rng<28)]=ID['dirt_with_roots'];materials[bare&(rng<65)]=ID['coarse_dirt'];materials[bare&(rng>=65)]=ID['dirt']
  low=arrays.get('lowcover')
  if low is not None:low[(wet|reed|heath|bog|bracken)&(rng<28)]=ID['fern'];low[grass&(rng<18)]=ID['short_grass'];low[scrub&(rng<16)]=ID['fern']
 report={'status':'applied','priority_cells':int(validp.sum()),'living_cells':int(validl.sum()),'priority_river_features':river_count,'sources':source_rows,'resolution':'source polygons; not a 1m habitat survey','policy':'Natural-ground texture context only; priority river reach lines are retained for habitat context and never determine shorelines or bed elevations.'}
 np.savez_compressed(packed/'park.npz',**arrays);meta['payload_sha256']=sha(packed/'park.npz');meta['uk_habitat_context']=report;(packed/'park.json').write_text(json.dumps(meta,indent=2));return report

