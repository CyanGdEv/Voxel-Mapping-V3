import * as THREE from 'three';
import DetailWorker from './detail.worker.js?worker&inline';
import {wantedChunks,MAX_DETAIL_CHUNKS} from './detail-model.js';
export class DetailView{
 constructor(scene,overview,palette,info,read,onChange,onError){
   Object.assign(this,{scene,overview,palette,info,read,onChange,onError,loaded:new Map(),failed:new Set(),desired:new Map(),pending:null,epoch:1,last:0,closed:false});
   this.worker=new DetailWorker();this.worker.onmessage=({data})=>this.result(data);
   this.worker.onerror=()=>{this.onError('Detail meshing worker failed; overview retained.');this.dispose();};
   this.materials=[false,true].map(w=>new THREE.MeshStandardMaterial({map:overview.texture,roughness:w?.35:.95,transparent:w,opacity:w?.68:1,depthWrite:!w}));
 }
 setTexture(texture){for(const m of this.materials){m.map=texture;m.needsUpdate=true;}}
 update(camera,now){
   if(this.closed||now-this.last<.12)return;this.last=now;
   // At aerial overview height do not load ground detail. The fly camera
   // must approach the world, not merely pass over it at kilometres altitude.
   const ground=this.overview.bounds?.[4]??320;
   const list=camera.position.y>ground+160?[]:wantedChunks(camera.position.x,camera.position.z,this.info.width_chunks,this.info.height_chunks);
   this.desired=new Map(list.map(c=>[c.key,c]));
   for(const [key,meshes] of this.loaded)if(!this.desired.has(key)){this.remove(meshes);this.loaded.delete(key);}
   for(const key of this.failed)if(!this.desired.has(key))this.failed.delete(key);
   this.mask();
   if(this.pending)return;
   const next=list.find(c=>!this.loaded.has(c.key)&&!this.failed.has(c.key));
   if(next)this.fetch(next);
 }
 async fetch(c){
   const epoch=this.epoch;this.pending=c.key;
   try{
     const p=await this.read(c.x,c.z);
     if(this.closed||epoch!==this.epoch)return;
     if(p.x!==c.x||p.z!==c.z||p.id!==this.info.id||p.encoding!=='u16le-xyz-halo-v1'||p.data.length>340000)throw Error('Invalid detail chunk response');
     if(!this.desired.has(c.key)){this.pending=null;return;}
     const binary=atob(p.data),bytes=Uint8Array.from(binary,x=>x.charCodeAt(0));
     this.worker.postMessage({key:c.key,epoch,buffer:bytes.buffer,palette:this.palette},[bytes.buffer]);
   }catch(e){if(!this.closed){this.failed.add(c.key);this.pending=null;this.onError('Chunk detail unavailable; overview retained.');}}
 }
 result(m){
   if(this.closed||m.epoch!==this.epoch||m.key!==this.pending)return;
   this.pending=null;if(!this.desired.has(m.key))return;
   if(m.error){this.failed.add(m.key);this.onError(m.error+'; overview retained.');return;}
   if(this.loaded.size>=MAX_DETAIL_CHUNKS)return;
   const c=this.desired.get(m.key),meshes=[];
   for(let i=0;i<m.layers.length;i++){
     const l=m.layers[i];if(!l.index.length)continue;
     const g=new THREE.BufferGeometry();
     for(const [name,size]of [['position',3],['normal',3],['uv',2]])g.setAttribute(name,new THREE.BufferAttribute(l[name],size));
     g.setIndex(new THREE.BufferAttribute(l.index,1));g.computeBoundingSphere();
     const mesh=new THREE.Mesh(g,this.materials[i]);mesh.position.set(c.x*16,0,c.z*16);this.scene.add(mesh);meshes.push(mesh);
   }
   this.loaded.set(m.key,meshes);this.mask();
 }
 mask(){
   const keys=[...this.loaded.keys()];const signature=keys.join(';');
   if(signature!==this.signature){this.signature=signature;this.overview.setDetailMask(keys.map(k=>k.split(',').map(Number)));this.onChange(keys.length);}
 }
 remove(meshes){for(const m of meshes){this.scene.remove(m);m.geometry.dispose();}}
 dispose(){
   if(this.closed)return;this.closed=true;this.epoch++;this.worker.terminate();
   for(const meshes of this.loaded.values())this.remove(meshes);this.loaded.clear();
   for(const m of this.materials)m.dispose();this.overview.setDetailMask([]);this.onChange(0);
 }
}
