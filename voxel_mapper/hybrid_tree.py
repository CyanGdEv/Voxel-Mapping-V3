"""Reference-inspired hybrid Minecraft trees, standalone morphology trial.

All geometry is synthetic, not a measured individual tree. The caller may
supply a measured allowed(x,y,z) predicate; nothing is grown outside it.
"""
import math
from collections import Counter,deque
import numpy as np
from voxel_mapper.metric_forest import connected_to_root
from voxel_mapper.crown_quality import shape_quality

def generate(family,height,width,seed,*,allowed=None,apex=None,measured=False,leaf_noise=.22):
    if family not in ("broadleaf","conifer") or not 6<=height<=(64 if measured else 32) or not (3 if measured else 5)<=width<=(65 if measured else 24):
        raise ValueError("Unsupported tree family or dimensions")
    if not 0<=leaf_noise<=.35:raise ValueError("Bounded foliage noise required")
    rng=np.random.default_rng(seed);con=family=="conifer";H=height;R=(width-1)/2
    phase=float(rng.uniform(0,2*math.pi));lean=float(rng.uniform(.08,.22))*R
    bark="spruce" if con else ("dark_oak" if H>=15 else "oak")
    fence="spruce_fence" if con or bark=="dark_oak" else "oak_fence"
    leaf="spruce_leaves" if con else bark+"_leaves"
    second=leaf if con else "oak_leaves" if bark=="dark_oak" else "birch_leaves"
    wood={};rank={};lobes=[];anchors=[];spine={}
    def permitted(p):
        x,y,z=p
        return 0<=y<H and x*x+z*z<=(R+.05)**2 and (allowed is None or allowed(p))
    def put(p,n,priority):
        p=tuple(map(int,p))
        if not permitted(p):return False
        if priority>=rank.get(p,-1):wood[p]=n;rank[p]=priority
        return True
    def log(axis):return bark+"_log"+("" if axis==1 else "_"+("x" if axis==0 else "z"))
    def segment(a,b,*,thin=False,priority=2):
        # Face-connected stepwise rasterization of each curved limb.
        a=np.array(a,float);b=np.array(b,float);old=np.rint(a).astype(int)
        out=[tuple(old)]
        if not permitted(tuple(old)):return []
        for t in np.linspace(0,1,max(2,int(np.linalg.norm(b-a)*6)+1))[1:]:
            nxt=np.rint(a+(b-a)*t).astype(int)
            for i in (1,0,2):
                while old[i]!=nxt[i]:
                    q=old.copy();q[i]+=int(np.sign(nxt[i]-old[i]))
                    p=tuple(q)
                    if not put(p,fence if thin else log(i),priority):return out
                    old=q;out.append(p)
        return out
    def lobe(p,rx,ry,rz):
        lobes.append((np.array(p,float),np.array([rx,ry,rz],float)))
        anchors.append(tuple(map(int,p)))
    top=H-2 if con else max(3,int(H*.77))
    put((0,0,0),log(1),8);last=(0,0,0);spine[0]=last
    for y in range(1,top+1):
        t=y/H;curve=lean*t*(.65+.35*math.sin(phase+3*t))
        target=(int(round(curve*math.cos(phase))),y,int(round(curve*math.sin(phase))))
        route=segment(last,target,thin=y>H*(.30 if con else .53),priority=6)
        if not route or route[-1]!=target:break
        last=target;spine[y]=last
    if len(spine)<3:return {},{"status":"withheld_stem"}
    # Roots: asymmetric full logs transition to bottom slabs on the ground.
    for k,(dx,dz) in enumerate(((1,0),(0,1),(-1,0),(0,-1))):
        if H<9 and k>=2:continue
        if put((dx,0,dz),log(0 if dx else 2),7):
            put((2*dx,0,2*dz),bark+"_slab",5)
    def branch(y,angle,length,rise,rx,ry,rz):
        start=spine.get(y)
        if start is None:return
        end=np.array(start,float)+np.array([math.cos(angle)*length,rise,math.sin(angle)*length])
        end[1]=min(H-2,end[1]);rad=math.hypot(end[0],end[2])
        if rad>R-.45:end[[0,2]]*=(R-.45)/rad
        joint=np.array(start,float)+(end-start)*.42;joint[1]-=.35
        first=segment(start,joint,thin=con and y>H*.38,priority=3)
        if not first:return
        last=first[-1];route=segment(last,end,thin=True,priority=2)
        p=route[-1] if route else last
        if len(first)+len(route)<2:return
        # A small slab shoulder directly above a primary branch joint.
        if not con and H>=10 and len(first)>2:
            q=first[1];shoulder=(q[0],q[1]+1,q[2])
            if shoulder not in wood:put(shoulder,bark+"_slab",1)
        lobe(p,rx,ry,rz)
    if con:
        # Overlapping but uneven whorls. Lower skirt is fuller than the apex.
        levels=list(range(max(2,int(H*.23)),top+1,max(2,int(H*.15))))
        for i,y in enumerate(levels):
            t=y/H;radius=R*(1-t)**.65
            for k in range(3):
                angle=phase+i*1.7+k*2*math.pi/3+float(rng.uniform(-.25,.25))
                branch(y,angle,max(.8,radius*.72*float(rng.uniform(.8,1.1))),float(rng.uniform(-.25,.8)),
                    max(1.2,radius*.56),max(1.25,H*.105),max(1.2,radius*.52))
        lobe(apex if apex is not None else (last[0],H-1,last[2]),max(.85,R*.24),max(1.2,H*.10),max(.85,R*.24))
    else:
        # Spread branches from multiple heights into large asymmetric clusters.
        count=6+H//4
        for i in range(count):
            frac=i/max(1,count-1);y=max(2,min(top,int(H*(.32+.39*frac))))
            angle=phase+i*2.399963+float(rng.uniform(-.30,.30))
            radius=R*(.57-.18*frac)*float(rng.uniform(.8,1.15))
            branch(y,angle,radius,H*float(rng.uniform(.13,.22)),max(1.45,R*float(rng.uniform(.37,.53))),
                   max(1.45,H*float(rng.uniform(.12,.19))),max(1.45,R*float(rng.uniform(.37,.53))))
        # A rounded top mass attached to the highest main leader.
        lobe(apex if apex is not None else (last[0],H-2,last[2]),max(1.4,R*.43),max(1.7,H*.18),max(1.4,R*.42))
    # Sample rounded cluster envelopes, not a heightmap shell. Coherent noise
    # roughens outer leaf surfaces; overlapping clusters merge naturally.
    result=dict(wood)
    # Separate random stream leaves branch and root geometry unchanged.
    fringe_rng=np.random.default_rng(np.random.SeedSequence([seed,2861]))
    for center,radii in lobes:
        # Independent orientation/phase at each actual branch-tip lobe.
        # Coarse and fine waves create clustered irregularities rather than
        # independent random holes throughout the foliage.
        angles=fringe_rng.uniform(0,2*math.pi,3)
        direction=fringe_rng.normal(size=(2,3))
        direction/=np.maximum(np.linalg.norm(direction,axis=1,keepdims=True),1e-8)
        ux,uy,uz=direction[0];vx,vy,vz=direction[1]
        a,b,c=angles
        lo=np.floor(center-radii-1).astype(int);hi=np.ceil(center+radii+1).astype(int)
        for x in range(lo[0],hi[0]+1):
            for y in range(max(2,lo[1]),min(H-1,hi[1])+1):
                for z in range(lo[2],hi[2]+1):
                    p=(x,y,z)
                    if p in wood or not permitted(p):continue
                    d=float(np.sum(((np.array(p)-center)/radii)**2))
                    noise=.12*math.sin(x*1.4+y*.9+z*.7+phase)+.10*math.cos(z*2.1-x*.8+y*1.7)
                    # Keep the dense inner core and highest silhouette intact.
                    # Perturb only the lobe fringe, relative to its own anchor.
                    if leaf_noise and y!=H-1 and d>=.55:
                        dx,dy,dz=x-center[0],y-center[1],z-center[2]
                        local=.58*math.sin(1.55*(ux*dx+uy*dy+uz*dz)+a)
                        local+=.29*math.sin(2.65*(vx*dx+vy*dy+vz*dz)+b)
                        local+=.13*math.sin(3.35*dx-2.1*dy+1.7*dz+c)
                        noise+=leaf_noise*local
                    if d<=1+noise:
                        result[p]=second if math.sin(x*.8+z*.6+y*.55+phase)>.65 else leaf
    # Preserve the exact requested upper quantized height via the existing top
    # lobe, never create an unsupported bare pole to reach a return.
    result=connected_to_root(result,(0,0,0))
    if not result:return {},{"status":"withheld_disconnected"}
    height_actual=max(y for x,y,z in result)+1
    q=shape_quality(result,(0,0,0),height_actual)
    counts=Counter(result.values())
    stats={"status":"generated" if q["plausible"] and (height_actual==H or (measured and height_actual==H-1)) else "withheld_shape_or_height",
        "family":family,"height_requested":H,"width_requested":width,"height_actual":height_actual,
        "width_actual":max(max(p[0] for p in result)-min(p[0] for p in result)+1,max(p[2] for p in result)-min(p[2] for p in result)+1),
        "seed":seed,"branch_local_leaf_noise":leaf_noise,"branch_cluster_anchors":len(anchors),"log_blocks":sum(n for b,n in counts.items() if "_log" in b),
        "fence_blocks":sum(n for b,n in counts.items() if b.endswith("_fence")),
        "slab_blocks":sum(n for b,n in counts.items() if b.endswith("_slab")),"shape_quality":q,"block_counts":dict(counts)}
    return (result if stats["status"]=="generated" else {}),stats
