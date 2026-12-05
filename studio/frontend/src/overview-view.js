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
    this.tileMeta=new THREE.InstancedBufferAttribute(new Float32Array(this.spec.capacity*3),3);this.geometry.setAttribute('tileMeta',this.tileMeta);this.tileMeta.setUsage(THREE.DynamicDrawUsage);
    this.detailMask=Array.from({length:9},()=>new THREE.Vector2(-99999,-99999));
  }
  append(buffer){
    const cells=new Int32Array(buffer);
    if(cells.length%4||this.received+cells.length/4>this.spec.capacity)throw Error('Overview tile limit exceeded');
    for(let i=0;i<cells.length;i+=4){
      const [x,y,z,id]=cells.subarray(i,i+4),t=tileTransform(this.spec,x,y,z,id);
      if(!this.palette.has(id)||this.palette.get(id)==='air')throw Error('Unknown overview block');
      const k=x+(-z-1)*this.spec.nx;if(this.seen.has(k))throw Error('Duplicate overview tile');this.seen.add(k);
      this.matrix.makeScale(t.width??t.step,1,t.depth??t.step);this.matrix.setPosition(t.x,t.y,t.z);
      this.mesh.setMatrixAt(this.received,this.matrix);this.tileMeta.setXYZ(this.received,id,t.width??t.step,t.depth??t.step);if(!this.texture)this.mesh.setColorAt(this.received,this.color.setHex(materialColor(this.palette.get(id))));
      this.received++;
      this.bounds=[0,Math.min(this.bounds?.[1]??y,y),0,this.spec.w,Math.max(this.bounds?.[4]??y+1,y+1),this.spec.h];
    }
    this.mesh.instanceMatrix.needsUpdate=true;this.tileMeta.needsUpdate=true;if(this.mesh.instanceColor)this.mesh.instanceColor.needsUpdate=true;
  }
  setDetailMask(chunks){for(let i=0;i<9;i++)this.detailMask[i].set(...(chunks[i]||[-99999,-99999]));}
  setTexture(texture){
    const atlasSize=Math.max(8,2**Math.ceil(Math.log2(Math.sqrt(Math.max(...this.palette.keys())*3))));
    this.texture?.dispose();this.texture=texture;
    this.mesh.instanceColor=null;this.material.map=texture;
    this.material.onBeforeCompile=shader=>{
      shader.uniforms.overviewAtlasSize={value:atlasSize};shader.uniforms.detailMask={value:this.detailMask};
      shader.vertexShader='attribute vec3 tileMeta; varying vec2 overviewUV; varying vec3 overviewMeta; varying float overviewFace; varying vec2 detailXZ;\n'+shader.vertexShader;
      shader.vertexShader=shader.vertexShader.replace('#include <begin_vertex>', '#include <begin_vertex>\n detailXZ=(instanceMatrix*vec4(position,1.0)).xz; overviewMeta=tileMeta; overviewFace=normal.y>0.5?0.0:(normal.y< -0.5?2.0:1.0); overviewUV=uv*vec2(abs(normal.x)>0.5?tileMeta.z:tileMeta.y,abs(normal.y)>0.5?tileMeta.z:1.0);');
      shader.fragmentShader='uniform float overviewAtlasSize; varying vec2 overviewUV; varying vec3 overviewMeta; varying float overviewFace; varying vec2 detailXZ; uniform vec2 detailMask[9];\n'+shader.fragmentShader;
      shader.fragmentShader=shader.fragmentShader.replace('#include <map_fragment>', 'for(int i=0;i<9;i++){if(all(equal(floor(detailXZ/16.0),detailMask[i]))) discard;} float atlasTile=(overviewMeta.x-1.0)*3.0+overviewFace; vec2 atlasCell=vec2(mod(atlasTile,overviewAtlasSize),floor(atlasTile/overviewAtlasSize)); vec2 repeatUV=vec2(overviewUV.x,-overviewUV.y); vec2 texUV=(vec2(atlasCell.x,overviewAtlasSize-1.0-atlasCell.y)+0.25+fract(repeatUV)*0.5)/overviewAtlasSize; vec4 sampled=textureGrad(map,texUV,dFdx(repeatUV)*0.5/overviewAtlasSize,dFdy(repeatUV)*0.5/overviewAtlasSize); diffuseColor*=vec4(sampled.rgb,1.0);');
    };
    this.material.customProgramCacheKey=()=> 'regional-texture-atlas-v2';this.material.needsUpdate=true;
  }
  tick(dt,speed){
    this.credit+=dt*speed;
    const n=Math.min(this.received-this.played,Math.floor(this.credit));
    this.credit=this.received===this.played+n?0:this.credit-n;
    if(n<=0)return false;this.played+=n;this.mesh.count=this.played;return true;
  }
  dispose(){this.scene.remove(this.mesh);this.geometry.dispose();this.material.dispose();this.texture?.dispose();this.mesh.dispose();}
}
