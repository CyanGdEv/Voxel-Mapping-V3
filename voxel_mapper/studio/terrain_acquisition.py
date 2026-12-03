"""Automatic public OS Terrain 50 acquisition with bounded, cached downloads."""
import hashlib
import io
import json
import math
import re
import uuid
import zipfile
from pathlib import Path
from urllib.parse import urljoin, urlsplit
import requests
from pyproj import Transformer
from .terrain import Terrain

CATALOG='https://api.os.uk/downloads/v1/products/Terrain50/downloads'
SOURCE={'id':'terrain','url':'https://osdatahub.os.uk/downloads/open/Terrain50',
        'license':'OGL-3.0; contains OS data © Crown copyright and database right',
        'resolution_m':50,'sampling':'nearest source grid cell; 1 m output is resampled'}
MAX_BYTES=256*1024*1024

def grid_name(e,n):
    e100,n100=math.floor(e/100000),math.floor(n/100000)
    if not (0<=e100<=6 and 0<=n100<=12):raise ValueError('Automatic OS Terrain 50 covers Great Britain only. Select an area in Great Britain.')
    letters='ABCDEFGHJKLMNOPQRSTUVWXYZ'
    first=(19-n100)-(19-n100)%5+math.floor((e100+10)/5)
    second=((19-n100)*5)%25+e100%5
    return letters[first]+letters[second]+str(math.floor(e%100000/10000))+str(math.floor(n%100000/10000))

def required_grids(bounds):
    w,s,e,n=bounds;project=Transformer.from_crs(4326,27700,always_xy=True)
    points=[project.transform(lon,lat) for lon in (w,(w+e)/2,e) for lat in (s,(s+n)/2,n)]
    minx,miny=min(p[0] for p in points),min(p[1] for p in points)
    maxx,maxy=max(p[0] for p in points),max(p[1] for p in points)
    return {grid_name(x*10000,y*10000) for x in range(math.floor(minx/10000),math.floor(maxx/10000)+1) for y in range(math.floor(miny/10000),math.floor(maxy/10000)+1)}

class Mosaic:
    def __init__(self,grids):
        self.grids=grids;self.cell=max(g.cell for g in grids.values())
        self.project=Transformer.from_crs(4326,27700,always_xy=True)
    def height_at(self,lon,lat):
        x,y=self.project.transform(lon,lat)
        grid=self.grids.get(grid_name(x,y))
        if not grid:raise ValueError('OS Terrain 50 has no elevation coverage for part of the selection. No flat terrain was substituted.')
        return grid.height_at(lon,lat)

def _trusted(url):
    host=urlsplit(url).hostname or ''
    if urlsplit(url).scheme!='https' or not (host=='api.os.uk' or host.endswith('.blob.core.windows.net')):
        raise ValueError('OS download returned an unsupported location')

def acquire(acquisition,bounds,job,folder,checkpoint=lambda:None,progress=lambda **kw:None):
    needed=required_grids(bounds)
    def catalogue():
        try:
            response=requests.get(CATALOG,timeout=30);response.raise_for_status()
            return response.json()
        except (requests.RequestException,ValueError):
            raise ValueError('OS elevation catalogue unavailable. Check connectivity and retry; cached data is retained.') from None
    items,_=acquisition.cached('os-terrain50-catalogue-v1',catalogue,'os-terrain50',job)
    item=next((v for v in items if v.get('area')=='GB' and 'ASCII' in v.get('format','')),None)
    if not item or not re.fullmatch('[0-9a-fA-F]{32}',item.get('md5','')):
        raise ValueError('OS Terrain 50 catalogue has no supported ASCII elevation package')
    if not 0<int(item.get('size',0))<=MAX_BYTES:raise ValueError('OS elevation package exceeds the supported download size')
    package=acquisition.root/('terrain50-'+item['md5'].lower()+'.zip')
    def digest(path):
        with path.open('rb') as stream:return hashlib.file_digest(stream,'md5').hexdigest()
    if not acquisition.settings['cache'] or not package.exists() or digest(package)!=item['md5'].lower():
        url=item['url'];part=package.with_suffix('.'+uuid.uuid4().hex+'.part')
        try:
            for redirect in range(5):
                checkpoint();_trusted(url);acquisition.reserve('os-terrain50',job)
                response=requests.get(url,stream=True,timeout=(20,60),allow_redirects=False)
                with response:
                    if response.status_code in (301,302,303,307,308):
                        url=urljoin(url,response.headers.get('Location',''));continue
                    response.raise_for_status();received=0
                    with part.open('wb') as stream:
                        for chunk in response.iter_content(1024*1024):
                            checkpoint();received+=len(chunk)
                            if received>MAX_BYTES:raise ValueError('OS elevation download exceeds the size limit')
                            stream.write(chunk);progress(downloaded_bytes=received,total_bytes=int(item['size']))
                    break
            else:raise ValueError('OS elevation download returned too many redirects')
            if digest(part)!=item['md5'].lower():raise ValueError('OS elevation download failed integrity verification. Retry to download again.')
            part.replace(package)
        except requests.RequestException:
            raise ValueError('OS elevation download failed. Check connectivity and retry; completed cached data is retained.') from None
        finally:part.unlink(missing_ok=True)
    checkpoint();grids={};evidence=[]
    folder=Path(folder);folder.mkdir(parents=True,exist_ok=True)
    def accept(name,data):
        stem=Path(name).name.upper()
        match=re.match(r'^([A-Z]{2}[0-9]{2})(?:[^0-9]|$)',stem)
        if not match or match[1] not in needed or not stem.endswith('.ASC'):return
        if len(data)>8*1024*1024:raise ValueError('OS elevation tile exceeds supported size')
        grid=Terrain(data.decode('utf-8-sig'))
        if grid.cell!=50:raise ValueError('Unexpected OS Terrain 50 source resolution')
        code=match[1];grids[code]=grid
        (folder/(code+'.asc')).write_bytes(data)
        evidence.append({'grid':code,'sha256':hashlib.sha256(data).hexdigest()})
    with zipfile.ZipFile(package) as archive:
        for member in archive.infolist():
            checkpoint();stem=Path(member.filename).name.upper()
            if not any(stem.startswith(code) for code in needed):continue
            if member.file_size>16*1024*1024:raise ValueError('OS elevation tile archive exceeds supported size')
            if stem.endswith('.ASC'):accept(stem,archive.read(member))
            elif stem.endswith('.ZIP'):
                with zipfile.ZipFile(io.BytesIO(archive.read(member))) as nested:
                    for inner in nested.infolist():
                        if inner.filename.lower().endswith('.asc'):
                            if inner.file_size>8*1024*1024:raise ValueError('OS elevation tile exceeds supported size')
                            accept(inner.filename,nested.read(inner))
    if needed-set(grids):raise ValueError('OS Terrain 50 has no grid for this selection. Select an area on land in Great Britain.')
    source={**SOURCE,'package_md5':item['md5'].lower(),'tiles':evidence}
    (folder/'provenance.json').write_text(json.dumps(source,indent=2))
    return Mosaic(grids),source
