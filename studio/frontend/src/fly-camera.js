// Free-flight input scoped to a focused viewport, never to form fields.
export const FLY_KEYS=new Set(['KeyW','KeyA','KeyS','KeyD','Space','ControlLeft','ControlRight','ShiftLeft','ShiftRight','KeyQ','KeyE']);
export function movement(keys,yaw,dt,speed){
  const forward=Number(keys.has('KeyW'))-Number(keys.has('KeyS'));
  const right=Number(keys.has('KeyD'))-Number(keys.has('KeyA'));
  const up=Number(keys.has('Space')||keys.has('KeyE'))-Number(keys.has('ControlLeft')||keys.has('ControlRight')||keys.has('KeyQ'));
  const length=Math.hypot(forward,right,up);
  if(!length)return [0,0,0];
  const scale=Math.min(.1,Math.max(0,dt))*speed*(keys.has('ShiftLeft')||keys.has('ShiftRight')?4:1)/length;
  return [(right*Math.cos(yaw)-forward*Math.sin(yaw))*scale,up*scale,(-forward*Math.cos(yaw)-right*Math.sin(yaw))*scale];
}
export class FlyCamera{
  constructor(camera,controls,canvas,onChange){
    Object.assign(this,{camera,controls,canvas,onChange,enabled:false,keys:new Set(),yaw:0,pitch:0,drag:null,speed:24});
    canvas.tabIndex=0;canvas.setAttribute('aria-label','World viewport. Enable fly mode to move with WASD.');
    canvas.addEventListener('keydown',e=>{
      if(!this.enabled||e.metaKey||e.altKey)return;
      if(e.code==='Escape'){e.preventDefault();this.setEnabled(false);return;}
      if(FLY_KEYS.has(e.code)){e.preventDefault();this.keys.add(e.code);}
    });
    window.addEventListener('keyup',e=>this.keys.delete(e.code));
    canvas.addEventListener('blur',()=>this.clear());window.addEventListener('blur',()=>this.clear());
    document.addEventListener('visibilitychange',()=>{if(document.hidden)this.clear();});
    canvas.addEventListener('contextmenu',e=>{if(this.enabled)e.preventDefault();});
    canvas.addEventListener('pointerdown',e=>{
      if(!this.enabled)return;
      canvas.focus({preventScroll:true});
      if(e.button!==0&&e.button!==2)return;
      e.preventDefault();this.drag={x:e.clientX,y:e.clientY,id:e.pointerId};canvas.setPointerCapture(e.pointerId);
    });
    canvas.addEventListener('pointermove',e=>{
      if(!this.enabled||this.drag?.id!==e.pointerId)return;
      this.yaw-=(e.clientX-this.drag.x)*.003;this.pitch=Math.max(-1.55,Math.min(1.55,this.pitch-(e.clientY-this.drag.y)*.003));
      this.drag.x=e.clientX;this.drag.y=e.clientY;this.applyRotation();this.onChange(true);
    });
    for(const type of ['pointerup','pointercancel','lostpointercapture'])canvas.addEventListener(type,()=>{this.drag=null;});
    canvas.addEventListener('wheel',e=>{if(this.enabled){e.preventDefault();this.speed=Math.max(2,Math.min(2048,this.speed*Math.exp(-e.deltaY*.001)));this.onChange(true);}}, {passive:false});
  }
  clear(){this.keys.clear();this.drag=null;}
  applyRotation(){this.camera.rotation.set(this.pitch,this.yaw,0,'YXZ');}
  setEnabled(value){
    value=Boolean(value);if(value===this.enabled)return;
    this.clear();this.enabled=value;this.controls.enabled=!value;
    if(value){
      this.controls.update();
      this.camera.rotation.reorder('YXZ');this.yaw=this.camera.rotation.y;this.pitch=this.camera.rotation.x;
      this.canvas.focus({preventScroll:true});
    }else{
      // Orbit around a point ahead of the current view, not the old centre.
      const distance=Math.max(4,Math.min(128,this.speed*2));
      this.controls.target.set(this.camera.position.x-Math.sin(this.yaw)*Math.cos(this.pitch)*distance,
        this.camera.position.y+Math.sin(this.pitch)*distance,this.camera.position.z-Math.cos(this.yaw)*Math.cos(this.pitch)*distance);
      this.controls.update();
    }
    this.onChange(value);
  }
  tick(dt){
    if(!this.enabled||document.activeElement!==this.canvas)return false;
    const [x,y,z]=movement(this.keys,this.yaw,dt,this.speed);
    if(!x&&!y&&!z)return false;
    this.camera.position.x+=x;this.camera.position.y+=y;this.camera.position.z+=z;return true;
  }
}
