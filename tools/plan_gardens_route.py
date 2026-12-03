"""Find a bounded mapped route using existing terrain; no new path geometry."""
from collections import deque
import json
from pathlib import Path
import numpy as np

def plan(packed,connection,output):
    a=np.load(packed/'sources.npz');height=a['dtm_y'].copy();mask=np.isin(a['ground'],[6,7,8,9,11]);p=json.loads(connection.read_text())
    for x,z in p['all_deck_cells']:mask[z,x]=True;height[z,x]=p['deck_block_y']
    # Gardens envelope only, bounded to the completed acquisition.
    bounds=np.zeros(mask.shape,bool);bounds[579:854,258:838]=True;mask&=bounds
    start=tuple(p['anchors'][0]);parents={start:None};distance={start:0};queue=deque([start]);h,w=height.shape
    while queue:
        x,z=queue.popleft()
        for nx,nz in [(x+1,z),(x-1,z),(x,z+1),(x,z-1)]:
            node=(nx,nz)
            if 0<=nx<w and 0<=nz<h and mask[nz,nx]and node not in parents and abs(int(height[nz,nx])-int(height[z,x]))<=1:
                parents[node]=(x,z);distance[node]=distance[(x,z)]+1;queue.append(node)
    end=max(distance,key=distance.get);route=[];current=end
    while current is not None:route.append(current);current=parents[current]
    route.reverse();stairs={};conflicts=set()
    for first,second in zip(route,route[1:]):
        x,z=first;nx,nz=second;delta=int(height[nz,nx])-int(height[z,x])
        if not delta:continue
        low,high=(first,second)if delta>0 else(second,first);dx,dz=high[0]-low[0],high[1]-low[1];direction={(1,0):0,(-1,0):1,(0,1):2,(0,-1):3}[(dx,dz)]
        key=(low[0],low[1])
        if key in conflicts:continue
        if key in stairs and stairs[key]['direction']!=direction:
            conflicts.add(key);stairs.pop(key);continue
        stairs[key]={'x':low[0],'z':low[1],'y':int(height[low[1],low[0]]),'direction':direction}
    result={'unresolved_two_direction_landings':[list(k)for k in sorted(conflicts)],'native_walkability_verified':False,'route':[[x,int(height[z,x]),z]for x,z in route],'stairs':list(stairs.values()),'reachable_mapped_cells':len(parents),'route_length_m':len(route)-1,'start':start,'end':end,'geometry_added':False,'production_repair':False,'limitations':['Farthest reachable mapped grid route, not a named visitor itinerary.','DTM rise constraints do not alone establish exact stair positions.','Native obstacles/headroom must be checked before export.']}
    output.write_text(json.dumps(result,indent=2));print('route',len(route)-1,'metres; stairs',len(stairs),'reachable',len(parents))
