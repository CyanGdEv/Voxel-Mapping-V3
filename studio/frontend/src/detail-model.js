// Local native chunk (18 x 384 x 18 with one-cell horizontal halo).
export const MAX_DETAIL_CHUNKS=9, MAX_FACES=24000;
export function wantedChunks(x,z,width,height){
 const cx=Math.floor(x/16),cz=Math.floor(z/16),out=[];
 if(cx<0||cz<0||cx>=width||cz>=height)return out;
 for(let dz=-1;dz<=1;dz++)for(let dx=-1;dx<=1;dx++){
   const a=cx+dx,b=cz+dz;if(a>=0&&b>=0&&a<width&&b<height)out.push({x:a,z:b,key:a+','+b,d:dx*dx+dz*dz});
 }
 return out.sort((a,b)=>a.d-b.d||a.z-b.z||a.x-b.x);
}
const faces=[
 [1,0,0,1,[[1,0,1],[1,0,0],[1,1,0],[1,1,1]]],
 [-1,0,0,1,[[0,0,0],[0,0,1],[0,1,1],[0,1,0]]],
 [0,1,0,0,[[0,1,1],[1,1,1],[1,1,0],[0,1,0]]],
 [0,-1,0,2,[[0,0,0],[1,0,0],[1,0,1],[0,0,1]]],
 [0,0,1,1,[[0,0,1],[1,0,1],[1,1,1],[0,1,1]]],
 [0,0,-1,1,[[1,0,0],[0,0,0],[0,1,0],[1,1,0]]]
];
export function meshChunk(buffer,palette){
 if(buffer.byteLength!==18*384*18*2)throw Error('Invalid native chunk payload');
 const v=new Uint16Array(buffer),names=palette.map(p=>p.name),atlas=Math.max(8,2**Math.ceil(Math.log2(Math.sqrt(Math.max(...palette.map(p=>p.id))*3))));
 const get=(x,y,z)=>y<0||y>=384?0:v[(x*384+y)*18+z];
 const slab=id=>names[id]?.endsWith('_slab')?.5:1,water=id=>names[id]==='water';
 const layers=[0,1].map(()=>({position:[],normal:[],uv:[],index:[]}));
 let count=0;
 for(let x=1;x<=16;x++)for(let y=0;y<384;y++)for(let z=1;z<=16;z++){
   const id=get(x,y,z);if(!id)continue;if(!names[id])throw Error('Unknown native block ID');
   const wet=water(id),height=wet&&!water(get(x,y+1,z))?8/9:slab(id),layer=layers[wet?1:0];
   for(const [dx,dy,dz,face,corners]of faces){
     const n=get(x+dx,y+dy,z+dz);let bottom=0;
     if(n&&(!water(n)||wet)){
       const nh=slab(n);
       if(dy>0){if(height===1||wet&&water(n))continue;}
       else if(dy<0){if(nh===1)continue;}
       else{if(nh>=height)continue;bottom=nh;}
     }
     if(++count>MAX_FACES)throw Error('Chunk exceeds bounded detail mesh budget');
     const first=layer.position.length/3,tile=id*3+face,col=tile%atlas,row=Math.floor(tile/atlas);
     for(let i=0;i<4;i++){
       const c=corners[i];layer.position.push(x-1+c[0],y-64+(c[1]?height:bottom),z-1+c[2]);layer.normal.push(dx,dy,dz);
       layer.uv.push((col+.25+[0,1,1,0][i]*.5)/atlas,1-(row+.25+[0,0,1,1][i]*.5)/atlas);
     }
     layer.index.push(first,first+1,first+2,first,first+2,first+3);
   }
 }
 return layers.map(l=>({position:new Float32Array(l.position),normal:new Float32Array(l.normal),uv:new Float32Array(l.uv),index:new Uint32Array(l.index)}));
}
