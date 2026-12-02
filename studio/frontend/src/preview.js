import * as THREE from 'three';
import { OrbitControls } from 'three/addons/controls/OrbitControls.js';
const colors = {building:0xd0bca3,path:0x89969b,parking:0x67747c,water:0x509cba,attraction:0xd8a267,structure:0xafa9b9};
export class Preview {
  constructor(host) {
    this.host=host; this.pending=[]; this.groups=new Map(); this.count=0; this.paused=false; this.speed=6000; this.lastFrame=performance.now(); this.carry=0;
    this.scene=new THREE.Scene();this.scene.background=new THREE.Color('#121a20');
    this.scene.fog=new THREE.FogExp2('#121a20',.00065);
    this.camera=new THREE.PerspectiveCamera(45,1,.1,5000);this.camera.position.set(150,180,210);
    try { this.renderer=new THREE.WebGLRenderer({antialias:true,powerPreference:'high-performance'}); }
    catch {host.innerHTML='<p class="empty">GPU preview unavailable. Generation and artifacts remain available.</p>';return;}
    this.renderer.setPixelRatio(Math.min(devicePixelRatio,1.5));host.append(this.renderer.domElement);
    this.controls=new OrbitControls(this.camera,this.renderer.domElement);this.controls.enableDamping=true;this.controls.maxPolarAngle=Math.PI/2-.03;
    this.scene.add(new THREE.HemisphereLight(0xf1f6ff,0x626954,2.5));const light=new THREE.DirectionalLight(0xffffff,3);light.position.set(80,200,60);this.scene.add(light);
    const grid=new THREE.GridHelper(1200,75,0x3e5558,0x263438);grid.position.y=-.55;this.scene.add(grid);
    this.geometry=new THREE.BoxGeometry(.97,.97,.97);this.matrix=new THREE.Matrix4();this.looked=false;
    this.resize=new ResizeObserver(()=>{const {width,height}=host.getBoundingClientRect();if(width&&height){this.renderer.setSize(width,height);this.camera.aspect=width/height;this.camera.updateProjectionMatrix();}});this.resize.observe(host);
    this.animate=()=>{this.frame=requestAnimationFrame(this.animate);const now=performance.now(),dt=Math.min(.1,(now-this.lastFrame)/1000);this.lastFrame=now;if(!this.paused)this.flush(dt);if(this.cinematic)this.controls.autoRotate=true;else this.controls.autoRotate=false;this.controls.update();this.renderer.render(this.scene,this.camera);};this.animate();
  }
  add(blocks){if(this.count+this.pending.length>=100000)return;this.pending.push(...blocks.slice(0,100000-this.count-this.pending.length));}
  flush(dt){
    this.carry+=this.speed*dt;
    const allowance=Math.floor(this.carry);this.carry-=allowance;
    const dirty=new Set();
    for(const b of this.pending.splice(0,allowance)) {
      const key=`${Math.floor(b.x/16)},${Math.floor(b.z/16)},${b.kind}`;
      let group=this.groups.get(key);
      if(!group||group.count===group.instanceMatrix.count){
        const grows=group&&group.count<4096;
        const capacity=grows?group.count*2:64;
        const mesh=new THREE.InstancedMesh(this.geometry,new THREE.MeshStandardMaterial({color:colors[b.kind]||0xaaa999,roughness:.88}),capacity);
        mesh.count=0;
        if(grows){mesh.instanceMatrix.array.set(group.instanceMatrix.array);mesh.count=group.count;this.scene.remove(group);dirty.delete(group);group.dispose();group.material.dispose();}
        this.scene.add(mesh);group=mesh;this.groups.set(key,group);
      }
      // Engine z points north; render north as -z without changing source coordinates.
      this.matrix.makeTranslation(b.x,b.y,-b.z);group.setMatrixAt(group.count++,this.matrix);dirty.add(group);this.count++;
      if(!this.looked){this.controls.target.set(0,b.y+10,0);this.camera.position.set(150,b.y+180,210);this.looked=true;}
    }
    for(const mesh of dirty){mesh.instanceMatrix.needsUpdate=true;mesh.computeBoundingSphere();}
  }
  reset(){this.pending=[];this.count=0;this.looked=false;this.scene.traverse(o=>{if(o.isInstancedMesh){o.dispose();o.material.dispose();}});for(const o of [...this.scene.children])if(o.isInstancedMesh)this.scene.remove(o);this.groups.clear();}
}
