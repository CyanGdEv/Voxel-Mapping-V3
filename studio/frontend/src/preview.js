import * as THREE from 'three';
import {OrbitControls} from 'three/addons/controls/OrbitControls.js';
import MeshWorker from './construction.worker.js?worker&inline';
import {makeBlockAtlas} from './block-textures';
import {decodePage} from './preview-codec.js';
import {OverviewView} from './overview-view.js';
import {FlyCamera} from './fly-camera.js';
import {DetailView} from './detail-view.js';
export class Preview {
  constructor(host,{read,onStats=()=>{},onError=()=>{},onFly=()=>{}}={}){
    Object.assign(this,{host,read,onStats,onError,job:null,available:0,received:0,played:0,paused:false,speed:6000,meshes:new Map(),palette:[],custom:{},busy:false,fetching:false,generation:0,manualCamera:false,visible:true,dirtyFrame:true,meshing:0,settleUntil:0});
    this.scene=new THREE.Scene();this.scene.background=new THREE.Color('#111c23');
    this.scene.fog=new THREE.FogExp2('#111c23',.00035);
    this.camera=new THREE.PerspectiveCamera(45,1,.1,100000);this.camera.position.set(150,180,210);
    try{this.renderer=new THREE.WebGLRenderer({antialias:true,powerPreference:'high-performance'});}
    catch{this.onError('GPU construction view unavailable. Generation continues.');return;}
    this.renderer.setPixelRatio(Math.min(devicePixelRatio,1.5));host.append(this.renderer.domElement);
    this.controls=new OrbitControls(this.camera,this.renderer.domElement);this.controls.enableDamping=true;this.controls.maxPolarAngle=Math.PI*.49;
    this.controls.addEventListener('start',()=>{this.manualCamera=true;this.dirtyFrame=true;});
    this.controls.addEventListener('change',()=>{this.dirtyFrame=true;});
    this.fly=new FlyCamera(this.camera,this.controls,this.renderer.domElement,value=>{this.manualCamera=true;this.dirtyFrame=true;if(value)this.cinematic=false;onFly(value,this.fly?.speed??24);});
    this.scene.add(new THREE.HemisphereLight(0xe8f2ff,0x677356,2));const sun=new THREE.DirectionalLight(0xfff1dc,2.6);sun.position.set(-100,250,120);this.scene.add(sun);
    this.grid=new THREE.GridHelper(1024,64,0x3e5558,0x263438);this.grid.position.y=-.03;this.scene.add(this.grid);
    this.worker=new MeshWorker();this.worker.onmessage=e=>this.message(e.data);this.worker.onerror=e=>{this.busy=false;this.onError('Construction worker failed: '+e.message);};
    this.uniform={value:0};this.last=performance.now();
    this.resize=new ResizeObserver(()=>{const {width,height}=host.getBoundingClientRect();if(width&&height){this.renderer.setSize(width,height);this.camera.aspect=width/height;this.camera.updateProjectionMatrix();this.dirtyFrame=true;}});this.resize.observe(host);
    const animate=()=>{
      this.frame=requestAnimationFrame(animate);const now=performance.now()/1000,dt=Math.min(.1,now-this.last/1000);this.last=now*1000;
      if(!this.paused)this.uniform.value=now;
      if(this.visible&&this.overview&&!this.paused){
        const speed=Math.max(1,this.overview.spec.capacity/16)*(this.speed/6000);
        if(this.overview.tick(dt,speed)){this.played=this.overview.played;this.dirtyFrame=true;this.onStats({played:this.played,blocks:this.played,available:this.available,sample:true,sampleInfo:this.sampleInfo,meshing:0,paused:false,caughtUp:this.played===this.available});}
      }
      if(this.visible&&this.job&&!this.overview&&!this.busy&&!this.paused&&(this.played<this.received||this.meshing>0)){this.busy=true;this.worker.postMessage({type:'tick',job:this.token,now:this.uniform.value,dt,speed:this.speed,paused:this.paused});}
      if(!this.visible)return;
      if(this.fly.enabled){if(this.fly.tick(dt))this.dirtyFrame=true;}else{this.controls.autoRotate=Boolean(this.cinematic);this.controls.autoRotateSpeed=.6;this.controls.update();}
      if(this.detail)this.detail.update(this.camera,now);
      if(this.dirtyFrame||(!this.fly.enabled&&this.cinematic)||now<this.settleUntil){this.dirtyFrame=false;this.renderer.render(this.scene,this.camera);}
    };animate();
  }
  setPaused(value){this.paused=Boolean(value);this.dirtyFrame=true;if(!this.paused)this.pull();}
  setFly(value){this.fly?.setEnabled(value);}
  setVisible(value){this.visible=Boolean(value);if(!this.visible)this.setFly(false);if(this.visible){this.dirtyFrame=true;this.pull();}}
  stopDetail(){if(this.detail){this.detail.dispose();this.detail=null;this.dirtyFrame=true;}}
  startDetail(info,read,onChange){if(!this.overview?.texture)throw Error('Textured overview must be ready first');this.stopDetail();this.detail=new DetailView(this.scene,this.overview,this.palette,info,read,n=>{this.dirtyFrame=true;onChange(n);},this.onError);}
  async begin(job,palette,info={}){
    this.stopDetail();this.setFly(false);
    if(this.overview){this.overview.dispose();this.overview=null;}
    this.sample=['bounded_surface_sample','whole_area_overview'].includes(info.preview_kind);this.sampleInfo=info;
    this.generation++;this.job=job;this.token=`${job}:${this.generation}`;this.palette=palette;this.available=this.received=this.played=0;this.busy=false;this.fetching=false;this.manualCamera=false;this.bounds=null;this.meshing=0;this.dirtyFrame=true;
    for(const meshes of this.meshes.values())for(const mesh of meshes){if(mesh){this.scene.remove(mesh);mesh.geometry.dispose();}}this.meshes.clear();
    this.worker?.postMessage({type:'reset',job:this.token,palette});
    if(info.preview_kind==='whole_area_overview'){
      if(!this.renderer)throw Error('GPU overview unavailable');
      this.overview=new OverviewView(this.scene,info,palette);try{await this.textures(this.custom);}catch(e){this.onError('Overview textures unavailable: '+e.message);}this.pull();return;
    }
    if(this.renderer)await this.textures(this.custom);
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
  setAvailable(count){this.available=Math.max(this.available,count);this.pull();}
  async pull(){
    if(!this.visible||!this.job||(!this.overview&&(!this.worker||!this.materials))||this.fetching||this.paused||this.received>=this.available||(!this.overview&&this.received-this.played>=32768))return;
    const job=this.job,generation=this.generation;const initialReceived=this.received;this.fetching=true;
    try{
      const page=await this.read(job,this.received,4096,typeof DecompressionStream!=='undefined');
      if(generation!==this.generation)return;
      if(page.offset!==this.received)throw new Error('Construction stream position mismatch');
      if(page.count){const buffer=await decodePage(page);
        if(generation!==this.generation)return;
        if(this.overview){this.overview.append(buffer);this.received+=page.count;this.bounds=this.overview.bounds;if(!this.manualCamera)this.fit();this.dirtyFrame=true;}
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
      if(changed&&!this.manualCamera)this.fit();
      this.onStats({...message,sample:this.sample,sampleInfo:this.sampleInfo,available:this.available,caughtUp:this.played===this.available&&message.meshing===0,paused:this.paused});this.pull();
    }
  }
  fit(){
    if(!this.bounds||!this.controls)return;
    this.setFly(false);
    const [x,y,z,x2,y2,z2]=this.bounds,center=new THREE.Vector3((x+x2)/2,(y+y2)/2,(z+z2)/2);
    const radius=Math.max(24,Math.hypot(x2-x,y2-y,z2-z)/2),distance=radius/Math.sin(this.camera.fov*Math.PI/360)*1.15;
    this.controls.target.copy(center);this.camera.position.copy(center).add(new THREE.Vector3(.8,1,.9).normalize().multiplyScalar(distance));this.dirtyFrame=true;
    this.grid.position.y=y-.03;this.grid.scale.setScalar(Math.max(1,Math.max(x2-x,z2-z)/800));
  }
  reset(){this.stopDetail();this.setFly(false);if(this.overview){this.overview.dispose();this.overview=null;}this.sample=false;this.sampleInfo=null;this.job=null;this.token=null;this.generation++;this.available=this.received=this.played=0;this.busy=false;this.fetching=false;for(const meshes of this.meshes.values())for(const mesh of meshes)if(mesh){this.scene.remove(mesh);mesh.geometry.dispose();}this.meshes.clear();this.meshing=0;this.dirtyFrame=true;this.onStats({played:0,available:0,blocks:0,caughtUp:false,meshing:0,paused:this.paused});}
}
