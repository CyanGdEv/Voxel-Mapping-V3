// Pure worker-side world model. Every source record is played; no sample cap.
const key=(x,y,z)=>`${x},${y},${z}`;
const slot=(x,y,z)=>((x&15)<<8)|((y&15)<<4)|(z&15);
export class Section {
  constructor(){this.sparse=new Map();this.cells=null;this.births=null;}
  get(i){return this.cells?this.cells[i]:(this.sparse.get(i)?.id||0);}
  set(i,id,born){
    if(this.cells){this.cells[i]=id;this.births[i]=born;return;}
    this.sparse.set(i,{id,born});
    if(this.sparse.size>=64){this.cells=new Uint16Array(4096);this.births=new Float32Array(4096);for(const [n,v] of this.sparse){this.cells[n]=v.id;this.births[n]=v.born;}this.sparse=null;}
  }
  *entries(){if(this.cells){for(let i=0;i<4096;i++)if(this.cells[i])yield [i,this.cells[i],this.births[i]];}else for(const [i,v]of this.sparse)yield [i,v.id,v.born];}
}
const faces=[
 {n:[1,0,0],corners:[[1,0,1],[1,0,0],[1,1,0],[1,1,1]],tile:1},
 {n:[-1,0,0],corners:[[0,0,0],[0,0,1],[0,1,1],[0,1,0]],tile:1},
 {n:[0,1,0],corners:[[0,1,1],[1,1,1],[1,1,0],[0,1,0]],tile:0},
 {n:[0,-1,0],corners:[[0,0,0],[1,0,0],[1,0,1],[0,0,1]],tile:2},
 {n:[0,0,1],corners:[[0,0,1],[1,0,1],[1,1,1],[0,1,1]],tile:1},
 {n:[0,0,-1],corners:[[1,0,0],[0,0,0],[0,1,0],[1,1,0]],tile:1},
];
export class VoxelWorld {
  constructor(palette){this.palette=new Map(palette.map(p=>[p.id,p]));this.atlasSize=Math.max(8,2**Math.ceil(Math.log2(Math.sqrt(Math.max(...palette.map(p=>p.id))*3))));this.sections=new Map();this.dirty=new Set();this.blocks=0;this.played=0;this.bounds=null;}
  get(x,y,z){return this.sections.get(key(Math.floor(x/16),Math.floor(y/16),Math.floor(z/16)))?.get(slot(x,y,z))||0;}
  water(id){return this.palette.get(id)?.name==='water';}
  height(id){return this.palette.get(id)?.name.endsWith('_slab')?.5:1;}
  place(x,y,z,id,born=0){
    if(!this.palette.has(id))throw new Error('Unknown backend material ID');
    this.played++;
    const cx=Math.floor(x/16),cy=Math.floor(y/16),cz=Math.floor(z/16),k=key(cx,cy,cz);
    let section=this.sections.get(k);if(!section){section=new Section();this.sections.set(k,section);}
    const index=slot(x,y,z),previous=section.get(index);
    if(previous&&(previous===id||this.palette.get(previous).priority>this.palette.get(id).priority))return;
    if(!previous)this.blocks++;
    section.set(index,id,born);this.dirty.add(k);
    for(const face of faces){const [dx,dy,dz]=face.n;const neighbor=key(Math.floor((x+dx)/16),Math.floor((y+dy)/16),Math.floor((z+dz)/16));if(neighbor!==k&&this.sections.has(neighbor))this.dirty.add(neighbor);}
    if(!this.bounds)this.bounds=[x,y,z,x+1,y+1,z+1];else for(let i=0;i<3;i++){const value=[x,y,z][i];this.bounds[i]=Math.min(this.bounds[i],value);this.bounds[i+3]=Math.max(this.bounds[i+3],value+1);}
  }
  mesh(k){
    const section=this.sections.get(k);if(!section)return null;
    const [cx,cy,cz]=k.split(',').map(Number),origin=[cx*16,cy*16,cz*16];
    const layers=[0,1].map(()=>({position:[],normal:[],uv:[],center:[],born:[],index:[],faces:0}));
    for(const [cell,id,birth]of section.entries()){
      const x=cell>>8,y=(cell>>4)&15,z=cell&15,wx=origin[0]+x,wy=origin[1]+y,wz=origin[2]+z;
      const water=this.water(id),height=water&&!this.water(this.get(wx,wy+1,wz))?8/9:this.height(id);
      const layer=layers[water?1:0];
      for(const face of faces){
        const [dx,dy,dz]=face.n,neighbor=this.get(wx+dx,wy+dy,wz+dz);
        let bottom=0;
        if(neighbor&&(!this.water(neighbor)||water)){
          const neighborHeight=this.height(neighbor);
          if(dy>0){if(height===1)continue;}
          else if(dy<0){if(neighborHeight===1)continue;}
          else{if(neighborHeight>=height)continue;bottom=neighborHeight;}
        }
        const first=layer.position.length/3,tile=(id-1)*3+face.tile,col=tile%this.atlasSize,row=Math.floor(tile/this.atlasSize);
        for(let i=0;i<4;i++){
          const c=face.corners[i];layer.position.push(x+c[0],y+(c[1]?height:bottom),z+c[2]);layer.normal.push(dx,dy,dz);
          const u=[0,1,1,0][i],v=[0,0,1,1][i];layer.uv.push((col+.25+u*.5)/this.atlasSize,1-(row+.25+v*.5)/this.atlasSize);
          layer.center.push(x+.5,y+height/2,z+.5);layer.born.push(birth);
        }
        layer.index.push(first,first+1,first+2,first,first+2,first+3);layer.faces++;
      }
    }
    this.dirty.delete(k);
    return {key:k,origin,layers:layers.map(l=>({position:new Float32Array(l.position),normal:new Float32Array(l.normal),uv:new Float32Array(l.uv),center:new Float32Array(l.center),born:new Float32Array(l.born),index:new Uint32Array(l.index),faces:l.faces}))};
  }
}
