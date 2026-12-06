// Pure validation and transforms for the area-adaptive visual tile grid.
export const MAX_TILES=262144;
export function overviewSpec(info){
  const step=info.tile_size_m,[w,h]=info.sample_extent_m||[],regional=info.regional_preview===true;
  const limit=regional?25080064:4000000;
  const allowed=regional?[1,2,4,8,16,32,64,128,256,512,1024]:[1,2,4,8,16];
  const nx=Math.ceil(w/step),nz=Math.ceil(h/step);
  if(!allowed.includes(step)||![w,h].every(v=>Number.isInteger(v)&&v>=16&&v%16===0)||w*h>limit||nx*nz!==info.maximum_records||info.maximum_records>MAX_TILES||Math.max(nx,nz)>32767)throw Error('Invalid overview extent');
  return {step,w,h,nx,nz,capacity:info.maximum_records};
}
export function tileTransform(spec,x,y,z,id){
  const nz=-z-1;
  if(![x,y,z,id].every(Number.isInteger)||x<0||x>=spec.nx||nz<0||nz>=spec.nz||y< -64||y>=320||id<1)throw Error('Invalid overview tile');
  const width=Math.min(spec.step,spec.w-x*spec.step),depth=Math.min(spec.step,spec.h-nz*spec.step);
  const tile={x:x*spec.step+width/2,y:y+.5,z:nz*spec.step+depth/2,step:spec.step,id};
  if(width!==spec.step||depth!==spec.step)Object.assign(tile,{width,depth});
  return tile;
}
export function revealCount(played,received,dt,speed){
  return Math.min(received,played+Math.max(0,Math.floor(dt*speed)));
}
