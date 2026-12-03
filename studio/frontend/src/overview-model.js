// Pure validation and transforms for the area-adaptive visual tile grid.
export const MAX_TILES=65536;
export function overviewSpec(info){
  const step=info.tile_size_m,[w,h]=info.sample_extent_m||[];
  if(![1,2,4,8,16].includes(step)||![w,h].every(v=>Number.isInteger(v)&&v>=16&&v%16===0)||w*h>4000000||w*h/step**2!==info.maximum_records||info.maximum_records>MAX_TILES)throw Error('Invalid overview extent');
  return {step,w,h,capacity:info.maximum_records};
}
export function tileTransform(spec,x,y,z,id){
  const nz=-z-1;
  if(![x,y,z,id].every(Number.isInteger)||x<0||x>=spec.w/spec.step||nz<0||nz>=spec.h/spec.step||y< -64||y>=320||id<1)throw Error('Invalid overview tile');
  // Thin tile, never an inferred filled geological column.
  return {x:(x+.5)*spec.step,y:y+.5,z:(nz+.5)*spec.step,step:spec.step,id};
}
export function revealCount(played,received,dt,speed){
  return Math.min(received,played+Math.max(0,Math.floor(dt*speed)));
}
