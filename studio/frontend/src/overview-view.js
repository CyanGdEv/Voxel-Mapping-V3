import * as THREE from 'three';
import {overviewSpec,tileTransform} from './overview-model.js';
function materialColor(name){
  if(name==='water')return 0x3786c5;
  if(name.includes('leaves')||name==='fern'||name==='short_grass')return 0x55813a;
  if(name.includes('grass'))return 0x7d9f4b;
  if(name.includes('dirt')||name.includes('mud'))return 0x886747;
  if(name.includes('sand'))return 0xc6b789;
  if(name.includes('brick')&&!name.includes('stone'))return 0xa45b47;
  if(name.includes('wood')||name.includes('plank')||name.includes('log'))return 0x9c7d50;
  const colors={white:0xe3e4dc,black:0x393e42,gray:0x858b8d,light_gray:0xb7b7af,red:0xad4946,orange:0xcc873d,yellow:0xd9bf58,lime:0x8eb947,green:0x597c38,blue:0x477eb4,cyan:0x519e9e,purple:0x855f9e,brown:0x825c47,pink:0xc68b9e};
  for(const key of Object.keys(colors).sort((a,b)=>b.length-a.length))if(name.startsWith(key+'_'))return colors[key];
  return 0x999c94;
}
export class OverviewView{
  constructor(scene,info,palette){
    this.spec=overviewSpec(info);this.scene=scene;this.palette=new Map(palette.map(p=>[p.id,p.name]));this.received=0;this.played=0;this.seen=new Set();this.bounds=null;
    this.geometry=new THREE.BoxGeometry(1,1,1);this.material=new THREE.MeshStandardMaterial({roughness:.88});
    this.mesh=new THREE.InstancedMesh(this.geometry,this.material,this.spec.capacity);this.mesh.count=0;
    this.mesh.frustumCulled=false;this.mesh.instanceMatrix.setUsage(THREE.DynamicDrawUsage);scene.add(this.mesh);
    this.matrix=new THREE.Matrix4();this.color=new THREE.Color();this.credit=0;
  }
  append(buffer){
    const cells=new Int32Array(buffer);
    if(cells.length%4||this.received+cells.length/4>this.spec.capacity)throw Error('Overview tile limit exceeded');
    for(let i=0;i<cells.length;i+=4){
      const [x,y,z,id]=cells.subarray(i,i+4),t=tileTransform(this.spec,x,y,z,id);
      if(!this.palette.has(id)||this.palette.get(id)==='air')throw Error('Unknown overview block');
      const k=x+(-z-1)*this.spec.nx;if(this.seen.has(k))throw Error('Duplicate overview tile');this.seen.add(k);
      this.matrix.makeScale(t.width??t.step,1,t.depth??t.step);this.matrix.setPosition(t.x,t.y,t.z);
      this.mesh.setMatrixAt(this.received,this.matrix);this.mesh.setColorAt(this.received,this.color.setHex(materialColor(this.palette.get(id))));
      this.received++;
      this.bounds=[0,Math.min(this.bounds?.[1]??y,y),0,this.spec.w,Math.max(this.bounds?.[4]??y+1,y+1),this.spec.h];
    }
    this.mesh.instanceMatrix.needsUpdate=true;if(this.mesh.instanceColor)this.mesh.instanceColor.needsUpdate=true;
  }
  tick(dt,speed){
    this.credit+=dt*speed;
    const n=Math.min(this.received-this.played,Math.floor(this.credit));
    this.credit=this.received===this.played+n?0:this.credit-n;
    if(n<=0)return false;this.played+=n;this.mesh.count=this.played;return true;
  }
  dispose(){this.scene.remove(this.mesh);this.geometry.dispose();this.material.dispose();this.mesh.dispose();}
}
