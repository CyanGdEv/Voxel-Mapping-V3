"""Durable full-construction stream. Geometry is paged independently of events.

Fixed-width LE x/y/z/material records keep paused previews on disk, not in the
worker's IPC queue. Every delivered reconstruction record is retained, including
later-overridden overlaps; the viewer applies the exporter's composition policy.
"""
import base64
import json
import struct
from pathlib import Path
from .palette import FEATURE_PALETTE

RECORD=struct.Struct('<iiii')
FORMAT='voxel-mapper-placements-v1'
PALETTE=[{'id':i+1,'kind':kind,'name':name,'priority':priority,'confidence':'inferred'}
         for i,(kind,(name,priority)) in enumerate(FEATURE_PALETTE.items())]
IDS={entry['kind']:entry['id'] for entry in PALETTE}

class PlacementWriter:
    def __init__(self,folder,palette=None):
        self.folder=Path(folder);self.count=0
        palette=palette or PALETTE
        self.ids={entry["kind"]:entry["id"] for entry in palette}
        (self.folder/'preview.json').write_text(json.dumps({'format':FORMAT,'stride':RECORD.size,'palette':palette,
            'coordinates':'Source x=east,y=up,z=north. Native display z=-z-1.','materials':'Inferred export palette; original preview textures are not official game assets.'}),encoding='utf-8')
        self.stream=(self.folder/'placements.bin').open('wb')

    def write(self,records):
        data=bytearray()
        for record in records:
            data.extend(RECORD.pack(record['x'],record['y'],record['z'],self.ids[record['kind']]))
        self.stream.write(data);self.stream.flush()
        self.count+=len(records)

    def write_native(self,cx,cz,volume,start):
        import numpy as np
        x,y,z=np.nonzero(volume)
        cells=np.empty((len(x),4),dtype='<i4')
        cells[:,0]=cx*16+x;cells[:,1]=start+y;cells[:,2]=-(cz*16+z)-1;cells[:,3]=volume[x,y,z]+1
        self.stream.write(cells.tobytes());self.stream.flush();self.count+=len(x)

    def close(self):self.stream.close()


def metadata(folder):
    folder=Path(folder)
    result=json.loads((folder/'preview.json').read_text(encoding='utf-8'))
    if result['format']!=FORMAT or result['stride']!=RECORD.size:raise ValueError('Unsupported construction stream')
    result['records']=(folder/'placements.bin').stat().st_size//RECORD.size
    return result


def read_page(folder,offset,limit=4096):
    if type(offset) is not int or offset<0 or type(limit) is not int or not 1<=limit<=4096:
        raise ValueError('Invalid construction stream page')
    path=Path(folder)/'placements.bin'
    available=path.stat().st_size//RECORD.size
    count=min(limit,max(0,available-offset))
    with path.open('rb') as stream:
        stream.seek(offset*RECORD.size);data=stream.read(count*RECORD.size)
    if len(data)%RECORD.size:raise ValueError('Construction stream is truncated')
    return {'offset':offset,'count':len(data)//RECORD.size,'available':available,'data':base64.b64encode(data).decode('ascii')}
