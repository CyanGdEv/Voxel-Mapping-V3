// Decode legacy full placement records and compact surface sample pages.
export async function decodePage(page){
  if(!Number.isInteger(page.count)||page.count<0||page.count>4096)throw Error('Invalid construction page count');
  const binary=atob(page.data),bytes=Uint8Array.from(binary,c=>c.charCodeAt(0));
  let raw=bytes;
  if(page.compression==='deflate'){
    if(typeof DecompressionStream==='undefined')throw Error('Compressed preview unsupported');
    const reader=new Blob([bytes]).stream().pipeThrough(new DecompressionStream('deflate')).getReader();
    const expected=page.count*8,parts=[];let size=0;
    try{for(;;){let {done,value}=await reader.read();if(done)break;size+=value.length;if(size>expected){await reader.cancel();throw Error('Preview decompression limit exceeded');}parts.push(value);}}
    finally{reader.releaseLock();}
    raw=new Uint8Array(size);let off=0;for(const part of parts){raw.set(part,off);off+=part.length;}
  }else if(page.compression&&page.compression!=='none')throw Error('Unknown preview compression');
  if(!page.encoding){
    if(raw.length!==page.count*16)throw Error('Truncated construction page');
    return raw.buffer;
  }
  if(page.encoding!=='i16-relative-v1'||raw.length!==page.count*8||!Array.isArray(page.origin)||page.origin.length!==3||!page.origin.every(Number.isSafeInteger))throw Error('Invalid compact construction page');
  const view=new DataView(raw.buffer,raw.byteOffset,raw.byteLength),out=new Int32Array(page.count*4);
  for(let i=0;i<page.count;i++){
    for(let axis=0;axis<3;axis++){const v=view.getInt16(i*8+axis*2,true)+page.origin[axis];if(v<-2147483648||v>2147483647)throw Error('Preview coordinate overflow');out[i*4+axis]=v;}
    out[i*4+3]=view.getUint16(i*8+6,true);
    if(!out[i*4+3])throw Error('Invalid preview palette ID');
  }
  return out.buffer;
}
