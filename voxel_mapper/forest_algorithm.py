"""User-supplied branching/lobe/space-colonisation algorithm, extracted without demo execution.
Original source SHA256: 01ecaaa376c6c26cfe706ed73b2e2ca0034378bda1404f11da32369153bb96dd
Synthetic tree morphology; observed targets are applied by metric_forest.py.
"""
import math,collections
from itertools import product
import numpy as np
from scipy.spatial import cKDTree
OFF=np.array(list(product([-.375,-.125,.125,.375],repeat=3)))
def generate(spec,seed):
    species,H,W=spec; rng=np.random.default_rng(seed); rad=W/2; crown=[]; nodes=[]; parents=[]; wood={}; rank={}
    bark={'birch':'birch','spruce':'spruce','pine':'spruce','beech':'dark_oak'}.get(species,'oak')
    palette={'birch':['birch_leaves','oak_leaves'],'spruce':['spruce_leaves'],'pine':['spruce_leaves','dark_oak_leaves'],'beech':['dark_oak_leaves','oak_leaves'],'garden':['oak_leaves','birch_leaves'],'willow':['oak_leaves','birch_leaves'],'oak':['oak_leaves','dark_oak_leaves']}[species]
    def put(p,n,r):
        p=tuple(map(int,p));
        if r>=rank.get(p,0): wood[p]=n;rank[p]=r
    def seg(a,b,fence,r):
        a=np.array(a);b=np.array(b); d=b-a; axis='xyz'[int(np.argmax(abs(d)))]; n=(('spruce' if bark in ('spruce','dark_oak') else 'oak')+'_fence') if fence else bark+'_log_'+axis
        old=np.floor(a+.5).astype(int);put(old,n,r)
        for t in np.linspace(0,1,max(2,int(np.linalg.norm(d)*8)+1)):
            new=np.floor(a+d*t+.5).astype(int)
            for i in np.argsort(-abs(d)):
                while old[i]!=new[i]:old[i]+=int(np.sign(new[i]-old[i]));put(old,n,r)
    def add(q,pa):nodes.append(np.array(q));parents.append(pa);return len(nodes)-1
    phase=rng.uniform(0,2*np.pi); lean=rng.uniform(.03,.12)*H; thin=species in ('birch','pine','spruce','garden'); con=species in ('pine','spruce'); willow=species=='willow'
    trunk_top=H*(.94 if con or species=='birch' else .80)
    def trunk(y):
        t=y/H; return np.array([lean*(t*.55+math.sin(t*4+phase)*t*.35)*math.cos(phase),y,lean*(t*.55+math.sin(t*4+phase)*t*.35)*math.sin(phase)])
    for y in np.linspace(0,trunk_top,max(3,int(trunk_top/.4))):add(trunk(y),len(nodes)-1)
    trunk_count=len(nodes)
    for i in range(1,trunk_count):seg(nodes[i-1],nodes[i],(thin and nodes[i][1]>min(2,H*.18)) or nodes[i][1]>H*.57,4)
    # Primary branching curves and independent foliage lobes.
    n= int(rng.integers(8,13)) if not con else int(H*.75)
    if willow:n=12
    for k in range(n):
        a=k*2.399963+phase+rng.uniform(-.45,.45)
        if con:
            y0=H*(.21+.70*k/max(n-1,1))+rng.uniform(-.45,.45)
            y0=float(np.clip(y0,.5,H-.5))  # Guard short conifer targets against fractional powers of negative radii.
            spread=rad*(1-y0/H)**(.72 if species=='spruce' else .43)*rng.uniform(.72,1.25)
            yend=y0+rng.uniform(-.35,.8)
            if species=='pine' and k<n*.35: spread*=.6
            rx=max(1.10,spread*.73);ry=max(1.05,H*.065);rz=rx*rng.uniform(.80,1.18)
        else:
            frac=k/max(n-1,1); y0=H*(.30+.43*frac)+rng.uniform(-.55,.55)
            spread=rad*(.70 if willow else .66)*rng.uniform(.68,1.15)*(1-.35*frac)
            if species=='birch':spread*=.88
            yend=min(H-1.4,y0+H*rng.uniform(.12,.25));rx=max(1.15,rad*rng.uniform(.36,.49));ry=max(1.05,H*rng.uniform(.12,.17));rz=rx*rng.uniform(.78,1.2)
            if willow:ry*=.78
        pa=min(range(trunk_count),key=lambda i:abs(nodes[i][1]-y0));start=nodes[pa].copy();end=trunk(y0)+np.array([math.cos(a)*spread,yend-y0,math.sin(a)*spread]);end[1]=yend
        last=pa;steps=max(4,int(np.linalg.norm(end-start)/.35));
        for j,t in enumerate(np.linspace(0,1,steps+1)[1:]):
            q=start+(end-start)*t;q[1]+=math.sin(math.pi*t)*(-.5 if not willow else H*.09);q[0]+=math.sin(math.pi*t)*rng.uniform(-.09,.09)
            ni=add(q,last);seg(nodes[last],q,thin or t>.40,2);last=ni
        crown.append([*end,rx,ry,rz]);
        if not con and H>=10 and k%2==0:
            # Fork secondary limbs from the primary branch's outer half.
            a2=a+rng.choice([-1,1])*.95; e2=end+np.array([math.cos(a2)*rad*.25,H*.045,math.sin(a2)*rad*.25]);e2[1]=min(e2[1],H-1.01)
            pp=max(pa,last-steps//2);prev=pp
            for t in np.linspace(.15,1,6):
                q=nodes[pp]+(e2-nodes[pp])*t;ni=add(q,prev);seg(nodes[prev],q,True,1);prev=ni
            crown.append([*e2,rx*.75,ry*.8,rz*.8])
    # Rounded apex lobe, not a flat horizontal cap.
    top=trunk(H-1);crown.append([*top,max(.65,rad*(.19 if con else .39)),1.05 if con else max(1.1,H*.12),max(.65,rad*(.19 if con else .36))]); crown=np.array(crown)
    # Keep highest lobe within the target height; canopy stays asymmetric.
    crown[:,1]=np.minimum(crown[:,1],H-.45*crown[:,4])
    def field(p):
        d=(p[...,None,:]-crown[:,:3])/crown[:,3:];return np.max(1-np.sum(d*d,axis=-1),axis=-1)
    def noise(p):
        x,y,z=np.moveaxis(p,-1,0);return .16*np.sin(x*1.3+y*.7+z*.6+phase)+.09*np.cos(x*2.4-y*1.9+z*1.6)+.06*np.sin(z*3.6+y*2.3)
    # Space colonisation, seeded by points inside the lobe envelopes.
    lo=np.floor(np.min(crown[:,:3]-crown[:,3:],axis=0)-1).astype(int); hi=np.ceil(np.max(crown[:,:3]+crown[:,3:],axis=0)+1).astype(int);hi[1]=H-1;lo[1]=max(2,lo[1]);
    pts=rng.uniform(lo,hi+1,(3500,3));pts=pts[field(pts)>.05];pts=pts[rng.choice(len(pts),min(650,len(pts)),replace=False)]
    firstfine=len(nodes)
    for _ in range(65):
        if not len(pts):break
        d,ix=cKDTree(nodes).query(pts); keep=d>.65;pts=pts[keep];d=d[keep];ix=ix[keep]; dirs=collections.defaultdict(list)
        for p,i in zip(pts[d<3.2],ix[d<3.2]):
            v=p-nodes[i];dirs[i].append(v/np.linalg.norm(v))
        if not dirs:break
        for i,vs in dirs.items():
            v=np.mean(vs,axis=0)+rng.normal(0,.045,3);v/=max(1e-8,np.linalg.norm(v));add(nodes[i]+.42*v,i)
    loads=np.ones(len(nodes));
    for i in range(len(nodes)-1,0,-1):loads[parents[i]]+=loads[i]
    for i in range(firstfine,len(nodes)):
        if loads[i]>=11 and nodes[i][1]<H-.5:seg(nodes[parents[i]],nodes[i],True,1)
    # 0.25m sampling, 64 subsamples per block. Coherent holes and foliage near actual branches.
    coords=np.array(list(product(range(lo[0],hi[0]+1),range(lo[1],hi[1]+1),range(lo[2],hi[2]+1))));leaf=set();tree=cKDTree(nodes)
    for batch in np.array_split(coords,max(1,len(coords)//500+1)):
        s=batch[:,None,:]+OFF;f=field(s)+noise(s);d,_=tree.query(s.reshape(-1,3));d=d.reshape(s.shape[:2]);f-=.13*np.maximum(0,d-1.3)
        occ=np.mean((f>.04)&(d<2.9),axis=1)
        leaf.update(tuple(p) for p,o in zip(batch,occ) if o>(.32 if species in ('beech','oak','willow') else .30))
    # Face-connected foliage groups touching wood; remove detached fragments.
    def neigh(p):
        for i in range(3):
            for sign in [-1,1]:q=list(p);q[i]+=sign;yield tuple(q)
    leaf-=wood.keys(); rem=set(leaf);leaf=set()
    while rem:
        q=[rem.pop()];g=set(q);touch=False
        while q:
            for v in neigh(q.pop()):
                if v in wood:touch=True
                if v in rem:rem.remove(v);g.add(v);q.append(v)
        if touch:leaf.update(g)
    if willow:
        # Irregular hanging strings, connected to the outer foliage.
        candidates=sorted(p for p in leaf if (p[0],p[1]-1,p[2]) not in leaf and math.hypot(p[0],p[2])>W*.24)
        for x,y,z in candidates:
            if rng.random()<.48:
                for dy in range(1,int(rng.integers(2,max(3,int(H*.32))))):
                    p=(x,y-dy,z)
                    if p[1]<2 or p in wood:break
                    leaf.add(p)
    # Roots on larger broadleaf trees; smaller trunks stay narrow.
    if not thin:
        for dx,dz in [(1,0),(-1,0),(0,1),(0,-1)]:
            if rng.random()<.85:
                put((dx,0,dz),bark+'_log_'+('x' if dx else 'z'),5)
                if W>=10 and rng.random()<.8:put((2*dx,0,2*dz),bark+'_slab',4)
    put((0,0,0),bark+'_log_y' if not thin else ('spruce_fence' if con else 'oak_fence') if H<8 else bark+'_log_y',5)
    treeblocks={p:palette[int(len(palette)>1 and math.sin(p[0]*.6+p[2]*.8+p[1]*.5+phase)>.57)] for p in leaf};treeblocks.update(wood)
    treeblocks={p:n for p,n in treeblocks.items() if 0<=p[1]<H}
    return treeblocks,len(nodes)
