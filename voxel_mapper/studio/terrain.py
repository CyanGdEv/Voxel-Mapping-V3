"""Measured British National Grid ASCII elevation; no invented missing heights."""
import math
from pyproj import Transformer

class Terrain:
    def __init__(self,text):
        lines=text.splitlines(); header={}
        while lines and lines[0].split()[0].lower() in {'ncols','nrows','xllcorner','yllcorner','xllcenter','yllcenter','cellsize','nodata_value'}:
            k,v=lines.pop(0).split();header[k.lower()]=float(v)
        self.width=int(header['ncols']);self.height=int(header['nrows']);self.cell=header['cellsize']
        if not 0 < self.width*self.height <= 4000000 or not self.cell>0:
            raise ValueError('Invalid elevation grid dimensions')
        self.x=header.get('xllcorner',header.get('xllcenter',0)-self.cell/2)
        self.y=header.get('yllcorner',header.get('yllcenter',0)-self.cell/2)
        self.nodata=header.get('nodata_value',-9999)
        self.values=[float(v) for line in lines for v in line.split()]
        if len(self.values)!=self.width*self.height or not all(math.isfinite(v) for v in self.values):
            raise ValueError('Incomplete elevation grid')
        self.project=Transformer.from_crs(4326,27700,always_xy=True)
    def height_at(self,lon,lat):
        x,y=self.project.transform(lon,lat)
        col=math.floor((x-self.x)/self.cell); row=self.height-1-math.floor((y-self.y)/self.cell)
        if not 0<=col<self.width or not 0<=row<self.height:
            raise ValueError('Elevation grid does not cover the whole selected area. Select a smaller area or another grid.')
        value=self.values[row*self.width+col]
        if value==self.nodata:raise ValueError('Elevation grid contains missing heights in the selection')
        return value
