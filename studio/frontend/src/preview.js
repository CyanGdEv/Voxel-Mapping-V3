import * as THREE from 'three';
import {OrbitControls} from 'three/addons/controls/OrbitControls.js';
import MeshWorker from './construction.worker.js?worker&inline';
import {makeBlockAtlas} from './block-textures';
import {decodePage} from './preview-codec.js';
import {OverviewView} from './overview-view.js';
import {FlyCamera} from './fly-camera.js';
import {DetailView} from './detail-view.js';
export class Preview {
  constructor(host,{read,onStats=()=>{},onError=()=>{},onFly=()=>{},preload=()=>Promise.resolve({})}={}){
    Object.assign(this,{host,read,onStats,onError,job:null,available:0,received:0,played:0,paused:false,speed:6000,meshes:new Map(),palette:[],custom:{},preloadedTextures:{},phaseMarkers:[],busy:false,fetching:false,generation:0,manualCamera:false,visible:true,dirtyFrame:true,meshing:0,settleUntil:0,regionLabel:'',regionMotion:null,regionQueue:[]});
    this.preloadPromise=Promise.resolve().then(preload).then(pack=>{this.preloadedTextures=pack||{};return this.preloadedTextures;}).catch(()=>({}));
    this.scene=new THREE.Scene();this.scene.background=new THREE.Color('#181713');
    this.scene.fog=new THREE.FogExp2('#181713',.00028);
    this.camera=new THREE.PerspectiveCamera(45,1,.1,100000);this.camera.position.set(150,180,210);
    try{this.renderer=new THREE.WebGLRenderer({antialias:true,powerPreference:'high-performance'});}
    catch{this.onError('GPU construction view unavailable. Generation continues.');return;}
    this.renderer.setPixelRatio(Math.min(devicePixelRatio,1.5));this.renderer.outputColorSpace=THREE.SRGBColorSpace;this.renderer.toneMapping=THREE.ACESFilmicToneMapping;this.renderer.toneMappingExposure=1.12;host.append(this.renderer.domElement);
    this.controls=new OrbitControls(this.camera,this.renderer.domElement);this.reduceMotion=window.matchMedia?.('(prefers-reduced-motion: reduce)').matches??false;this.controls.enableDamping=!this.reduceMotion;this.controls.maxPolarAngle=Math.PI*.49;
    this.controls.addEventListener('start',()=>{this.manualCamera=true;this.regionMotion=null;this.regionQueue=[];this.dirtyFrame=true;});
    this.controls.addEventListener('change',()=>{this.dirtyFrame=true;});
    this.fly=new FlyCamera(this.camera,this.controls,this.renderer.domElement,value=>{this.manualCamera=true;this.dirtyFrame=true;if(value)this.cinematic=false;onFly(value,this.fly?.speed??24);});
    this.scene.add(new THREE.HemisphereLight(0xf3e9d1,0x493e2d,1.15));
    const sun=new THREE.DirectionalLight(0xffdda0,2.15);sun.position.set(-100,250,120);sun.target.position.set(0,0,0);this.scene.add(sun,sun.target);this.sun=sun;
    const fill=new THREE.DirectionalLight(0x91a8b0,.42);fill.position.set(120,90,-140);this.scene.add(fill);
    this.grid=new THREE.GridHelper(1024,64,0x76602f,0x383126);this.grid.position.y=-.03;this.scene.add(this.grid);
    const canvas=this.renderer.domElement;canvas.tabIndex=0;canvas.setAttribute('role','application');canvas.setAttribute('aria-label','Interactive voxel world viewport. Drag to orbit, right-drag to pan, scroll to zoom. Press F to frame the world, or G to toggle WASD flight.');canvas.setAttribute('aria-keyshortcuts','F G Home ArrowUp ArrowDown ArrowLeft ArrowRight');
    canvas.addEventListener('keydown',event=>{
      if(event.altKey||event.ctrlKey||event.metaKey||event.target!==canvas)return;
      if(event.code==='KeyF'||event.code==='Home'){event.preventDefault();this.setFly(false);this.fit();return;}
      if(event.code==='KeyG'){event.preventDefault();this.setFly(!this.fly?.enabled);return;}
      if(this.fly?.enabled)return;
      if(event.code==='Equal'||event.code==='NumpadAdd'){event.preventDefault();this.zoom(.82);return;}
      if(event.code==='Minus'||event.code==='NumpadSubtract'){event.preventDefault();this.zoom(1.22);return;}
      const turn=Math.PI/36;
      if(event.code==='ArrowLeft'||event.code==='ArrowRight'||event.code==='ArrowUp'||event.code==='ArrowDown'){
        event.preventDefault();if(event.code==='ArrowLeft')this.controls.rotateLeft(turn);if(event.code==='ArrowRight')this.controls.rotateLeft(-turn);if(event.code==='ArrowUp')this.controls.rotateUp(turn);if(event.code==='ArrowDown')this.controls.rotateUp(-turn);this.controls.update();this.dirtyFrame=true;
      }
    });
    this.worker=new MeshWorker();this.worker.onmessage=e=>this.message(e.data);this.worker.onerror=e=>{this.busy=false;this.onError('Construction worker failed: '+e.message);};
    this.uniform={value:0};this.last=performance.now();
    this.resize=new ResizeObserver(()=>{const {width,height}=host.getBoundingClientRect();if(width&&height){this.renderer.setSize(width,height);this.camera.aspect=width/height;this.camera.updateProjectionMatrix();this.dirtyFrame=true;}});this.resize.observe(host);
    const animate=()=>{
      this.frame=requestAnimationFrame(animate);const now=performance.now()/1000,dt=Math.min(.1,now-this.last/1000);this.last=now*1000;
      if(!this.paused)this.uniform.value=now;
      if(this.visible&&this.overview&&!this.regionMotion&&!this.manualCamera&&!this.fly.enabled&&this.regionQueue.length&&this.played>=this.regionQueue[0].preview_records)this.startRegionMotion(this.regionQueue.shift());
      // Camera travel is presentation only: it must never pause the voxel
      // stream. The old gate made every region move look like a generation stall.
      if(this.visible&&this.overview&&!this.paused){
        let speed=Math.max(1,(this.overview.heightLayers?this.overview.streamLimit/30:this.overview.spec.capacity/16))*(this.speed/6000);
        if(!this.manualCamera&&this.regionQueue.length&&this.regionQueue[0].preview_records>this.played)speed=Math.min(speed,(this.regionQueue[0].preview_records-this.played)/Math.max(dt,.001));
        if(this.overview.tick(dt,speed)){this.played=this.overview.played;this.dirtyFrame=true;this.onStats({played:this.played,blocks:this.played,available:this.available,sample:true,sampleInfo:this.sampleInfo,meshing:0,paused:false,caughtUp:this.played===this.available});}
      }
      if(this.visible&&this.terrainReveal&&!this.paused){
        const reveal=this.terrainReveal;reveal.credit+=dt*this.speed;const add=Math.floor(reveal.credit);if(add>0){reveal.credit-=add;reveal.shown=Math.min(reveal.total,reveal.shown+add);this.terrainMesh.count=reveal.shown;this.dirtyFrame=true;this.onStats({played:reveal.shown,available:reveal.total,blocks:reveal.shown,sample:true,sampleInfo:reveal.info,meshing:0,paused:false,caughtUp:reveal.shown===reveal.total});}
      }
      if(this.visible&&this.job&&!this.overview&&!this.busy&&!this.paused&&(this.played<this.received||this.meshing>0)){this.busy=true;this.worker.postMessage({type:'tick',job:this.token,now:this.uniform.value,dt,speed:this.speed,paused:this.paused});}
      if(!this.visible)return;
      if(this.regionMotion&&!this.manualCamera&&!this.fly.enabled){const m=this.regionMotion,t=Math.min(1,(now-m.started)/m.duration),ease=t*t*(3-2*t);this.controls.target.copy(m.fromTarget).lerp(m.toTarget,ease);this.camera.position.copy(m.fromPosition).lerp(m.toPosition,ease);this.dirtyFrame=true;if(t>=1){this.regionMotion=null;this.regionLabel=`Area ${m.region.index}/${m.region.total} · ${m.region.chunks} chunks`;}}
      if(this.fly.enabled){if(this.fly.tick(dt))this.dirtyFrame=true;}else{this.controls.autoRotate=Boolean(this.cinematic&&!this.regionMotion&&!this.reduceMotion);this.controls.autoRotateSpeed=.6;this.controls.update();}
      if(this.detail)this.detail.update(this.camera,now);
      if(this.dirtyFrame||(!this.fly.enabled&&this.cinematic)||now<this.settleUntil){this.dirtyFrame=false;this.renderer.render(this.scene,this.camera);}
    };animate();
  }
  setPaused(value){this.paused=Boolean(value);this.dirtyFrame=true;if(!this.paused)this.pull();}
  zoom(factor){
    if(!this.controls)return;
    const offset=this.camera.position.clone().sub(this.controls.target).multiplyScalar(factor);
    this.camera.position.copy(this.controls.target).add(offset);this.controls.update();this.dirtyFrame=true;
  }
  setFly(value){this.fly?.setEnabled(value);}
  setVisible(value){this.visible=Boolean(value);if(!this.visible)this.setFly(false);if(this.visible){this.dirtyFrame=true;this.pull();}}
  stopDetail(){if(this.detail){this.detail.dispose();this.detail=null;this.dirtyFrame=true;}}
  markPhase(records,label){if(Number.isInteger(records)&&records>=0&&typeof label==='string'){this.phaseMarkers.push({records,label});this.overview?.markPhase(records,label);}}
  moveToRegion(region){
    this.hideTerrainRegion(region);
    if(!this.controls||this.manualCamera||this.fly?.enabled){this.regionLabel=`Area ${region.index}/${region.total} · ${region.chunks} chunks`;return;}
    // Preserve construction waypoints, but merge duplicate updates when the
    // same region is revisited in one phase. The queue stays bounded in practice.
    const previous=this.regionQueue[this.regionQueue.length-1];
    if(previous&&previous.x===region.x&&previous.z===region.z&&previous.layer===region.layer)this.regionQueue[this.regionQueue.length-1]=region;
    else this.regionQueue.push(region);
  }
  startRegionMotion(region){
    const top=region.layer==='Marking rides'?region.ride_height_max:region.height_max;
    const center=new THREE.Vector3(region.x+region.width/2,(region.height_min+top+1)/2,region.z+region.depth/2);
    const radius=Math.max(18,Math.hypot(region.width,top-region.height_min,region.depth)/2),distance=radius/Math.sin(this.camera.fov*Math.PI/360)*1.45;
    let direction=this.camera.position.clone().sub(this.controls.target);if(direction.lengthSq()<1)direction.set(.8,1,.9);direction.normalize();
    this.regionMotion={fromTarget:this.controls.target.clone(),toTarget:center,fromPosition:this.camera.position.clone(),toPosition:center.clone().addScaledVector(direction,distance),started:performance.now()/1000,duration:this.reduceMotion ? .01 : .09,region};
  }
  phaseAt(records){let lo=0,hi=this.phaseMarkers.length;while(lo<hi){const mid=(lo+hi)>>1;if(this.phaseMarkers[mid].records<=records)lo=mid+1;else hi=mid;}return lo?this.phaseMarkers[lo-1].label:'';}
  setTerrainPreview(event){
    if(!this.renderer)return;
    const raw=atob(event.heights),bytes=Uint8Array.from(raw,c=>c.charCodeAt(0));
    if(!Number.isInteger(event.rows)||!Number.isInteger(event.cols)||event.rows<2||event.cols<2||event.rows*event.cols>16384||bytes.byteLength!==event.rows*event.cols*2)throw Error('Invalid terrain preview');
    const heights=new Int16Array(bytes.buffer,bytes.byteOffset,bytes.byteLength/2);let low=Infinity,high=-Infinity;for(const value of heights){low=Math.min(low,value);high=Math.max(high,value);}
    const geometry=new THREE.BoxGeometry(1,1,1),side=new THREE.MeshStandardMaterial({color:0x876746,roughness:1}),top=new THREE.MeshStandardMaterial({color:0x739b45,roughness:1}),bottom=new THREE.MeshStandardMaterial({color:0x6b5037,roughness:1});
    const materials=[side,side,top,bottom,side,side],mesh=new THREE.InstancedMesh(geometry,materials,event.rows*event.cols);mesh.count=0;mesh.instanceMatrix.setUsage(THREE.DynamicDrawUsage);
    const matrix=new THREE.Matrix4(),width=event.width_m/event.cols,depth=event.depth_m/event.rows;
    for(let z=0;z<event.rows;z++)for(let x=0;x<event.cols;x++){
      const value=heights[z*event.cols+x],height=Math.max(1,value-low+1);matrix.makeScale(width,height,depth);matrix.setPosition((x+.5)*width,low+height/2,(z+.5)*depth);mesh.setMatrixAt(z*event.cols+x,matrix);
    }
    if(this.terrainMesh){this.scene.remove(this.terrainMesh);this.terrainMesh.geometry.dispose();for(const material of this.terrainMaterials||[]){material.map?.dispose();material.dispose();}}
    this.terrainMesh=mesh;this.terrainReveal={shown:0,total:event.rows*event.cols,credit:0,info:{preview_kind:'terrain_voxel_preview',sample_extent_m:[event.width_m,event.depth_m]}};this.terrainMaterials=materials;this.terrainGrid={rows:event.rows,cols:event.cols,cellWidth:width,cellDepth:depth,hidden:new Set()};this.scene.add(mesh);
    this.bounds=[0,low,0,event.width_m,high,event.depth_m];if(!this.manualCamera)this.fit();this.dirtyFrame=true;
    this.preloadPromise.then(async pack=>{
      if(this.terrainMesh!==mesh)return;
      const texture=async key=>{const url=pack[key];if(!url)return null;const image=new Image();await new Promise((resolve,reject)=>{image.onload=resolve;image.onerror=reject;image.src=url;});const map=new THREE.Texture(image);map.colorSpace=THREE.SRGBColorSpace;map.magFilter=THREE.NearestFilter;map.minFilter=THREE.NearestMipmapLinearFilter;map.generateMipmaps=true;map.needsUpdate=true;return map;};
      try{const [t,s,d]=await Promise.all([texture('grass_block:top'),texture('grass_block:side'),texture('dirt')]);if(this.terrainMesh!==mesh)return;if(t)top.map=t;if(s)side.map=s;if(d)bottom.map=d;materials.forEach(m=>m.needsUpdate=true);this.dirtyFrame=true;}catch{}
    });
  }
  startDetail(info,read,onChange){if(!this.overview?.texture)throw Error('Textured overview must be ready first');this.stopDetail();this.detail=new DetailView(this.scene,this.overview,this.palette,info,read,n=>{this.dirtyFrame=true;onChange(n);},this.onError);}
  hideTerrainRegion(region){
    const mesh=this.terrainMesh,grid=this.terrainGrid;if(!mesh||!grid)return;
    const x0=Math.max(0,Math.floor(region.x/grid.cellWidth)),x1=Math.min(grid.cols,Math.ceil((region.x+region.width)/grid.cellWidth));
    const z0=Math.max(0,Math.floor(region.z/grid.cellDepth)),z1=Math.min(grid.rows,Math.ceil((region.z+region.depth)/grid.cellDepth));
    if(x1<=x0||z1<=z0)return;
    const matrix=new THREE.Matrix4();matrix.makeScale(0,0,0);
    for(let z=z0;z<z1;z++)for(let x=x0;x<x1;x++){const index=z*grid.cols+x;if(grid.hidden.has(index))continue;mesh.setMatrixAt(index,matrix);grid.hidden.add(index);}
    mesh.instanceMatrix.needsUpdate=true;this.dirtyFrame=true;
  }
  async begin(job,palette,info={}){
    this.stopDetail();this.setFly(false);
    if(this.overview){this.overview.dispose();this.overview=null;}
    this.sample=['bounded_surface_sample','whole_area_overview','voxel_height_layers'].includes(info.preview_kind);this.sampleInfo=info;
    const terrainBounds=this.terrainMesh?this.bounds:null;
    this.generation++;this.job=job;this.token=`${job}:${this.generation}`;this.palette=palette;this.available=this.received=this.played=0;this.busy=false;this.fetching=false;this.manualCamera=false;this.autoFitted=Boolean(terrainBounds);this.bounds=terrainBounds;this.meshing=0;this.dirtyFrame=true;this.phaseMarkers=[];this.textureReady=false;this.regionLabel='';this.regionMotion=null;this.regionQueue=[];
    for(const meshes of this.meshes.values())for(const mesh of meshes){if(mesh){this.scene.remove(mesh);mesh.geometry.dispose();}}this.meshes.clear();
    this.worker?.postMessage({type:'reset',job:this.token,palette});
    if(!Object.keys(this.custom).length)this.custom=await this.preloadPromise;
    if(['whole_area_overview','voxel_height_layers'].includes(info.preview_kind)){
      if(!this.renderer)throw Error('GPU overview unavailable');
      this.overview=new OverviewView(this.scene,info,palette);if(info.height_range){this.bounds=[0,info.height_range[0],0,info.sample_extent_m[0],info.height_range[1]+1,info.sample_extent_m[1]];if(!this.manualCamera)this.fit();}try{await this.textures(this.custom);}catch(e){this.onError('Overview textures unavailable: '+e.message);}this.textureReady=true;this.pull();return;
    }
    if(this.renderer)await this.textures(this.custom);this.clearTerrainPreview();this.textureReady=true;
    this.pull();
  }
  async textures(custom){
    this.custom=custom;if(!this.palette.length||!this.renderer)return;
    const generation=this.generation,request=this.textureRequest=(this.textureRequest||0)+1,texture=await makeBlockAtlas(this.palette,custom,this.renderer.capabilities.maxTextureSize);
    if(generation!==this.generation||request!==this.textureRequest){texture.dispose();return;}
    if(this.overview){this.overview.setTexture(texture);this.detail?.setTexture(texture);this.dirtyFrame=true;return;}
    if(this.materials){this.materials.forEach(m=>m.dispose());this.texture.dispose();}
    this.texture=texture;
    this.materials=[false,true].map(water=>{
      const material=new THREE.MeshStandardMaterial({map:texture,roughness:water?.35:.95,transparent:water,opacity:water?.68:1,depthWrite:!water});
      material.onBeforeCompile=shader=>{shader.uniforms.constructionTime=this.uniform;shader.vertexShader='attribute float placedAt; attribute vec3 cellCenter; uniform float constructionTime;\n'+shader.vertexShader;
        shader.vertexShader=shader.vertexShader.replace('#include <begin_vertex>','#include <begin_vertex>\nfloat growth = smoothstep(0.0, 0.16, constructionTime - placedAt);\ntransformed = cellCenter + (transformed-cellCenter)*max(0.01,growth);');};
      return material;
    });
    for(const meshes of this.meshes.values())meshes.forEach((mesh,i)=>{if(mesh)mesh.material=this.materials[i];});this.dirtyFrame=true;
  }
  clearTerrainPreview(){if(!this.terrainMesh)return;this.scene.remove(this.terrainMesh);this.terrainMesh.geometry.dispose();for(const material of this.terrainMaterials||[]){material.map?.dispose();material.dispose();}this.terrainMesh=null;this.terrainReveal=null;this.terrainMaterials=null;this.terrainGrid=null;}
  setAvailable(count){this.available=Math.max(this.available,count);this.pull();}
  async pull(){
    if(!this.visible||!this.job||(!this.overview&&(!this.worker||!this.materials))||(this.overview&&!this.textureReady)||this.fetching||this.paused||this.received>=this.available||(!this.overview&&this.received-this.played>=32768))return;
    const job=this.job,generation=this.generation;const initialReceived=this.received;this.fetching=true;
    try{
      const page=await this.read(job,this.received,4096,typeof DecompressionStream!=='undefined');
      if(generation!==this.generation)return;
      if(page.offset!==this.received)throw new Error('Construction stream position mismatch');
      if(page.count){const buffer=await decodePage(page);
        if(generation!==this.generation)return;
        if(this.overview){this.overview.append(buffer);this.received+=page.count;this.bounds=this.overview.bounds;if(!this.manualCamera&&!this.autoFitted&&this.bounds&&!this.overview.heightLayers)this.fit();this.dirtyFrame=true;}
        else{this.worker.postMessage({type:'batch',job:this.token,buffer},[buffer]);this.received+=page.count;}}
    }catch(error){if(generation===this.generation){this.paused=true;this.onError(error.message);}}
    finally{if(generation===this.generation){this.fetching=false;if(this.overview&&this.received<this.available&&!this.paused&&this.visible&&this.received>initialReceived)this.pull();}}
  }
  message(message){
    if(message.job!==this.token)return;
    if(message.type==='error'){this.busy=false;this.paused=true;this.onError(message.message);return;}
    if(message.type==='mesh'){
      const previous=this.meshes.get(message.key)||[];
      previous.forEach(mesh=>{if(mesh){this.scene.remove(mesh);mesh.geometry.dispose();}});
      const meshes=message.layers.map((layer,i)=>{
        if(!layer.index.length)return null;
        const geometry=new THREE.BufferGeometry();
        for(const [attribute,field,size]of [['position','position',3],['normal','normal',3],['uv','uv',2],['cellCenter','center',3],['placedAt','born',1]])geometry.setAttribute(attribute,new THREE.BufferAttribute(layer[field],size));
        geometry.setIndex(new THREE.BufferAttribute(layer.index,1));geometry.computeBoundingSphere();
        const mesh=new THREE.Mesh(geometry,this.materials[i]);mesh.position.set(...message.origin);this.scene.add(mesh);return mesh;
      });this.meshes.set(message.key,meshes);this.dirtyFrame=true;this.settleUntil=performance.now()/1000+.2;
    }
    if(message.type==='status'){
      this.busy=false;this.played=message.played;this.meshing=message.meshing;const changed=message.bounds&&(!this.bounds||message.bounds.some((value,i)=>value!==this.bounds[i]));this.bounds=message.bounds;
      if(changed&&!this.manualCamera&&!this.autoFitted)this.fit();
      this.onStats({...message,sample:this.sample,sampleInfo:this.sampleInfo,available:this.available,caughtUp:this.played===this.available&&message.meshing===0,paused:this.paused});this.pull();
    }
  }
  fit(){
    if(!this.bounds||!this.controls)return;
    this.manualCamera=false;this.autoFitted=true;this.regionMotion=null;this.regionQueue=[];
    this.setFly(false);
    const [x,y,z,x2,y2,z2]=this.bounds,center=new THREE.Vector3((x+x2)/2,(y+y2)/2,(z+z2)/2);
    const radius=Math.max(24,Math.hypot(x2-x,y2-y,z2-z)/2),distance=radius/Math.sin(this.camera.fov*Math.PI/360)*1.15;
    this.controls.target.copy(center);this.camera.position.copy(center).add(new THREE.Vector3(.8,1,.9).normalize().multiplyScalar(distance));this.dirtyFrame=true;
    this.grid.position.y=y-.03;this.grid.scale.setScalar(Math.max(1,Math.max(x2-x,z2-z)/800));
  }
  reset(){this.stopDetail();this.setFly(false);if(this.overview){this.overview.dispose();this.overview=null;}if(this.terrainMesh){this.scene.remove(this.terrainMesh);this.terrainMesh.geometry.dispose();for(const material of this.terrainMaterials||[]){material.map?.dispose();material.dispose();}this.terrainMesh=null;this.terrainReveal=null;this.terrainMaterials=null;this.terrainGrid=null;}this.sample=false;this.sampleInfo=null;this.job=null;this.token=null;this.generation++;this.available=this.received=this.played=0;this.busy=false;this.fetching=false;for(const meshes of this.meshes.values())for(const mesh of meshes)if(mesh){this.scene.remove(mesh);mesh.geometry.dispose();}this.meshes.clear();this.meshing=0;this.dirtyFrame=true;this.regionLabel='';this.regionMotion=null;this.regionQueue=[];this.onStats({played:0,available:0,blocks:0,caughtUp:false,meshing:0,paused:this.paused});}
}
