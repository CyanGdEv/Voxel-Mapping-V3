import * as THREE from 'three';
// Original deterministic pixel art. No Mojang/game files are distributed.
function pixel(name,x,y,face){
  const noise=((x*7349+y*193+((x*y+17)*913))%19)-9;
  const plain=name.replace(/_log_[xyz]$/,'_log').replace(/_slab$/,'');
  let base={grass_block:face===0?[90,145,64]:[114,88,58],dirt:[114,88,58],stone_bricks:[132,132,130],stone:[123,124,121],gray_concrete:[126,133,137],black_concrete:[29,32,37],orange_concrete:[198,106,35],water:[47,112,192]}[name]||({brick_block:[160,85,63],brick:[160,85,63],andesite:[122,125,123],cobblestone:[115,117,113],coarse_dirt:[119,92,63],dirt_with_roots:[120,87,61],sandstone:[207,188,140],brown_mushroom_block:[149,111,84],glass:[170,205,211],glowstone:[218,174,83]}[plain])||(plain.includes('leaves')||plain==='fern'||plain==='short_grass'?[73,125,47]:/log|planks|fence/.test(plain)?[131,101,62]:plain.includes('stone')?[127,129,125]:[153,153,148]);
  if(name==='stone_bricks'&&(y%8===0||(x+(y<8?0:8))%16===0))base=[81,83,80];
  if(name==='stone'&&((x*3+y*5)%17<3))base=[105,108,105];
  const n=name.includes('concrete')?noise*.32:noise;
  return base.map(v=>Math.max(0,Math.min(255,v+n)));
}
export async function makeBlockAtlas(palette,custom={},maxTextureSize=4096){
  const images={};
  await Promise.all(Object.entries(custom).map(async([name,url])=>{const img=new Image();await new Promise((resolve,reject)=>{img.onload=resolve;img.onerror=()=>reject(new Error('Texture image could not be decoded'));img.src=url;});images[name]=img;}));
  const atlasSize=Math.max(8,2**Math.ceil(Math.log2(Math.sqrt(Math.max(...palette.map(p=>p.id))*3))));
  const maxTile=Math.floor(Math.min(maxTextureSize,2048)/(atlasSize*2));if(maxTile<16)throw Error('GPU texture atlas capacity is insufficient');
  const size=Math.min(maxTile,Math.max(16,...Object.values(images).map(i=>Math.min(64,i.width)))),pitch=size*2;
  const canvas=document.createElement('canvas');canvas.width=canvas.height=pitch*atlasSize;
  const context=canvas.getContext('2d');context.imageSmoothingEnabled=false;
  for(const entry of palette)for(let face=0;face<3;face++){
    const tile=(entry.id-1)*3+face,col=tile%atlasSize,row=Math.floor(tile/atlasSize),x=col*pitch,y=row*pitch;
    const image=images[entry.name+':'+['top','side','bottom'][face]]||images[entry.name];
    const source=document.createElement('canvas');source.width=source.height=16;
    const ctx=source.getContext('2d');const data=ctx.createImageData(16,16);
    for(let v=0;v<16;v++)for(let u=0;u<16;u++){const at=(v*16+u)*4;data.data.set([...pixel(entry.name,u,v,face),255],at);}ctx.putImageData(data,0,0);
    // Repeat edge pixels into padding to keep mipmaps from bleeding between tiles.
    context.drawImage(image||source,0,0,image?.width||16,image?.width||16,x+size/2,y+size/2,size,size);
    context.drawImage(canvas,x+size/2,y+size/2,1,size,x,y+size/2,size/2,size);
    context.drawImage(canvas,x+size*1.5-1,y+size/2,1,size,x+size*1.5,y+size/2,size/2,size);
    context.drawImage(canvas,x,y+size/2,pitch,1,x,y,pitch,size/2);
    context.drawImage(canvas,x,y+size*1.5-1,pitch,1,x,y+size*1.5,pitch,size/2);
  }
  const texture=new THREE.CanvasTexture(canvas);texture.colorSpace=THREE.SRGBColorSpace;
  texture.magFilter=THREE.NearestFilter;texture.minFilter=THREE.NearestMipmapLinearFilter;texture.anisotropy=4;
  return texture;
}
