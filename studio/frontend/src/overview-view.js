import * as THREE from 'three';
import {overviewSpec} from './overview-model.js';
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
    this.spec=overviewSpec(info);this.info=info;this.heightLayers=info.preview_kind==='voxel_height_layers';this.baseY=info.ground_base_y??0;this.scene=scene;this.palette=new Map(palette.map(p=>[p.id,p.name]));this.stoneId=palette.find(p=>p.name==='stone')?.id??2;this.received=0;this.played=0;this.tileSlots=new Map();this.visibleCount=0;this.featureSlots=new Map();this.featureCount=0;this.phaseMarkers=[];this.phaseIndex=0;this.activePhase='';this.streamQueue=[];this.queueHead=0;this.actionAt=0;this.streamLimit=info.maximum_stream_records||this.spec.capacity;this.bounds=null;
    this.geometry=new THREE.BoxGeometry(1,1,1);this.material=new THREE.MeshStandardMaterial({roughness:.88});
    this.mesh=new THREE.InstancedMesh(this.geometry,this.material,this.spec.capacity);this.mesh.count=0;
    this.mesh.frustumCulled=false;this.mesh.instanceMatrix.setUsage(THREE.DynamicDrawUsage);scene.add(this.mesh);
    this.matrix=new THREE.Matrix4();this.color=new THREE.Color();this.credit=0;
    this.tileMeta=new THREE.InstancedBufferAttribute(new Float32Array(this.spec.capacity*4),4);this.tileHeight=new THREE.InstancedBufferAttribute(new Float32Array(this.spec.capacity),1);this.geometry.setAttribute('tileMeta',this.tileMeta);this.geometry.setAttribute('tileHeight',this.tileHeight);this.tileMeta.setUsage(THREE.DynamicDrawUsage);this.tileHeight.setUsage(THREE.DynamicDrawUsage);
    if(this.heightLayers){this.featureGeometry=new THREE.BoxGeometry(1,1,1);this.featureMesh=new THREE.InstancedMesh(this.featureGeometry,this.material,this.spec.capacity*3);this.featureMesh.count=0;this.featureMesh.frustumCulled=false;this.featureMesh.renderOrder=1;this.featureMesh.instanceMatrix.setUsage(THREE.DynamicDrawUsage);scene.add(this.featureMesh);this.featureMeta=new THREE.InstancedBufferAttribute(new Float32Array(this.spec.capacity*12),4);this.featureHeight=new THREE.InstancedBufferAttribute(new Float32Array(this.spec.capacity*3),1);this.featureGeometry.setAttribute('tileMeta',this.featureMeta);this.featureGeometry.setAttribute('tileHeight',this.featureHeight);this.featureMeta.setUsage(THREE.DynamicDrawUsage);this.featureHeight.setUsage(THREE.DynamicDrawUsage);}
    this.detailMask=Array.from({length:9},()=>new THREE.Vector2(-99999,-99999));
  }
  markPhase(records,label){if(Number.isInteger(records)&&records>=0&&typeof label==='string')this.phaseMarkers.push({records,label});}
  append(buffer){
    const cells=new Int32Array(buffer);
    if(cells.length%4||this.received+cells.length/4>this.streamLimit)throw Error('Overview stream limit exceeded');
    let low=this.bounds?.[1]??Infinity,high=this.bounds?.[4]??-Infinity;
    for(let i=0;i<cells.length;i+=4){const x=cells[i],y=cells[i+1],z=cells[i+2],id=cells[i+3],nz=-z-1;if(x<0||x>=this.spec.nx||nz<0||nz>=this.spec.nz||y< -64||y>=320||!this.palette.has(id)||this.palette.get(id)==='air')throw Error('Invalid overview voxel');low=Math.min(low,y);high=Math.max(high,y+1);}
    if(cells.length)this.bounds=[0,low,0,this.spec.w,high,this.spec.h];
    if(cells.length){this.streamQueue.push(cells);this.received+=cells.length/4;}
  }
  setDetailMask(chunks){for(let i=0;i<9;i++)this.detailMask[i].set(...(chunks[i]||[-99999,-99999]));}
  setTexture(texture){
    const atlasSize=Math.max(8,2**Math.ceil(Math.log2(Math.sqrt(Math.max(...this.palette.keys())*3))));
    this.texture?.dispose();this.texture=texture;
    this.mesh.instanceColor=null;this.material.map=texture;
    this.material.onBeforeCompile=shader=>{
      shader.uniforms.overviewAtlasSize={value:atlasSize};shader.uniforms.detailMask={value:this.detailMask};
      shader.vertexShader='attribute vec4 tileMeta; attribute float tileHeight; varying vec2 overviewUV; varying vec4 overviewMeta; varying float overviewHeight; varying float overviewFace; varying vec2 detailXZ;\n'+shader.vertexShader;
      shader.vertexShader=shader.vertexShader.replace('#include <begin_vertex>', '#include <begin_vertex>\n detailXZ=(instanceMatrix*vec4(position,1.0)).xz; overviewMeta=tileMeta; overviewHeight=tileHeight; overviewFace=normal.y>0.5?0.0:(normal.y< -0.5?2.0:1.0); overviewUV=uv*vec2(abs(normal.x)>0.5?tileMeta.w:tileMeta.z,abs(normal.y)>0.5?tileMeta.w:tileHeight);');
      shader.fragmentShader='uniform float overviewAtlasSize; varying vec2 overviewUV; varying vec4 overviewMeta; varying float overviewHeight; varying float overviewFace; varying vec2 detailXZ; uniform vec2 detailMask[9];\n'+shader.fragmentShader;
      shader.fragmentShader=shader.fragmentShader.replace('#include <map_fragment>', 'for(int i=0;i<9;i++){if(all(equal(floor(detailXZ/16.0),detailMask[i]))) discard;} float blockId=overviewFace<0.5?overviewMeta.x:overviewMeta.y; float atlasTile=(blockId-1.0)*3.0+overviewFace; vec2 atlasCell=vec2(mod(atlasTile,overviewAtlasSize),floor(atlasTile/overviewAtlasSize)); vec2 repeatUV=vec2(overviewUV.x,-overviewUV.y); vec2 texUV=(vec2(atlasCell.x,overviewAtlasSize-1.0-atlasCell.y)+0.25+fract(repeatUV)*0.5)/overviewAtlasSize; vec4 sampled=textureGrad(map,texUV,dFdx(repeatUV)*0.5/overviewAtlasSize,dFdy(repeatUV)*0.5/overviewAtlasSize); float faceShade=overviewFace<0.5?1.0:(overviewFace>1.5?0.42:0.70); diffuseColor*=vec4(sampled.rgb*faceShade,1.0); if(overviewHeight>1.5&&abs(overviewFace-1.0)<0.1){float edge=min(fract(repeatUV.y),1.0-fract(repeatUV.y));if(edge<0.025)diffuseColor.rgb*=0.78;}');
    };
    if(this.featureMesh)this.featureMesh.instanceColor=null;
    this.material.customProgramCacheKey=()=> 'regional-texture-atlas-v3-height';this.material.needsUpdate=true;
  }
  tick(dt,speed){
    this.credit+=dt*speed;
    const n=Math.min(this.received-this.played,Math.floor(this.credit));
    this.credit=this.received===this.played+n?0:this.credit-n;
    if(n<=0)return false;
    let mainMin=this.spec.capacity,mainMax=-1,featureMin=this.spec.capacity*3,featureMax=-1;
    for(let c=0;c<n;c++){
      const batch=this.streamQueue[this.queueHead],i=this.actionAt,x=batch[i],y=batch[i+1],z=batch[i+2],id=batch[i+3],step=this.spec.step,tileX=x*step+step/2,tileZ=(-z-1)*step+step/2;
      if(!this.palette.has(id)||this.palette.get(id)==='air')throw Error('Unknown overview block');
      if(this.heightLayers){while(this.phaseIndex<this.phaseMarkers.length&&this.played>=this.phaseMarkers[this.phaseIndex].records)this.activePhase=this.phaseMarkers[this.phaseIndex++].label;}
      const phase=this.activePhase;let featureKind='';
      if(this.heightLayers){if(phase.includes('Filling water'))featureKind='w';else if(phase.includes('Painting paths')||phase.includes('Painting path details'))featureKind='p';else if(phase.includes('Marking buildings'))featureKind='b';else if(phase.includes('Marking rides'))featureKind='r';else if(phase.includes('Building final Minecraft voxel world'))featureKind='n';}
      const feature=Boolean(featureKind);
      if(feature){
        const key=featureKind+':'+x+':'+z;let slot=this.featureSlots.get(key);
        if(slot===undefined){if(this.featureCount>=this.spec.capacity*3)throw Error('Feature marker capacity exceeded');slot=this.featureCount++;this.featureSlots.set(key,slot);}
        const markerY=featureKind==='r'?y:y+.001;this.matrix.makeScale(step*.999,1,step*.999);this.matrix.setPosition(tileX,markerY+.5,tileZ);
        this.featureMesh.setMatrixAt(slot,this.matrix);this.featureMeta.setXYZW(slot,id,id,step,step);this.featureHeight.setX(slot,1);
        featureMin=Math.min(featureMin,slot);featureMax=Math.max(featureMax,slot);
        if(!this.texture)this.featureMesh.setColorAt(slot,this.color.setHex(materialColor(this.palette.get(id))));
      }else{
        const key=x+(-z-1)*this.spec.nx;let slot=this.tileSlots.get(key);
        if(slot===undefined){if(this.visibleCount>=this.spec.capacity)throw Error('Overview tile capacity exceeded');slot=this.visibleCount++;this.tileSlots.set(key,slot);}
        const height=this.heightLayers?Math.max(1,y-this.baseY+1):1;
        this.matrix.makeScale(step,height,step);this.matrix.setPosition(tileX,this.heightLayers?this.baseY+height/2:y+.5,tileZ);
        this.mesh.setMatrixAt(slot,this.matrix);this.tileMeta.setXYZW(slot,id,this.heightLayers?this.stoneId:id,step,step);this.tileHeight.setX(slot,height);
        mainMin=Math.min(mainMin,slot);mainMax=Math.max(mainMax,slot);
        if(!this.texture)this.mesh.setColorAt(slot,this.color.setHex(materialColor(this.palette.get(id))));
      }
      this.actionAt+=4;if(this.actionAt>=batch.length){this.queueHead++;this.actionAt=0;}
      this.played++;this.bounds=[0,Math.min(this.bounds?.[1]??y,y),0,this.spec.w,Math.max(this.bounds?.[4]??y+1,y+1),this.spec.h];
    }
    if(this.queueHead>16){this.streamQueue=this.streamQueue.slice(this.queueHead);this.queueHead=0;}
    this.mesh.count=this.visibleCount;if(mainMax>=mainMin){const count=mainMax-mainMin+1;this.mesh.instanceMatrix.clearUpdateRanges();this.mesh.instanceMatrix.addUpdateRange(mainMin*16,count*16);this.tileMeta.clearUpdateRanges();this.tileMeta.addUpdateRange(mainMin*4,count*4);this.tileHeight.clearUpdateRanges();this.tileHeight.addUpdateRange(mainMin,count);this.mesh.instanceMatrix.needsUpdate=true;this.tileMeta.needsUpdate=true;this.tileHeight.needsUpdate=true;}if(this.mesh.instanceColor)this.mesh.instanceColor.needsUpdate=true;
    if(this.featureMesh){this.featureMesh.count=this.featureCount;if(featureMax>=featureMin){const count=featureMax-featureMin+1;this.featureMesh.instanceMatrix.clearUpdateRanges();this.featureMesh.instanceMatrix.addUpdateRange(featureMin*16,count*16);this.featureMeta.clearUpdateRanges();this.featureMeta.addUpdateRange(featureMin*4,count*4);this.featureHeight.clearUpdateRanges();this.featureHeight.addUpdateRange(featureMin,count);this.featureMesh.instanceMatrix.needsUpdate=true;this.featureMeta.needsUpdate=true;this.featureHeight.needsUpdate=true;}if(this.featureMesh.instanceColor)this.featureMesh.instanceColor.needsUpdate=true;}return true;
  }
  dispose(){this.scene.remove(this.mesh);this.geometry.dispose();this.material.dispose();this.texture?.dispose();this.mesh.dispose();if(this.featureMesh){this.scene.remove(this.featureMesh);this.featureGeometry.dispose();this.featureMesh.dispose();}this.streamQueue=[];this.tileSlots.clear();this.featureSlots.clear();}
}
