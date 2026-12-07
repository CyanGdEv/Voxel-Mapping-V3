const fs = require('node:fs'); const path = require('node:path'); const crypto = require('node:crypto');
const Anvil = require('prismarine-provider-anvil').Anvil('1.20.4');
async function main() {
 const world=process.argv[2], manifest=JSON.parse(fs.readFileSync(path.join(world,'voxel-mapper-export.json')));
 const anvil=new Anvil(path.join(world,'region'));let blocks=0;
 try {
  for (const expected of manifest.chunks) {
   const chunk=await anvil.load(expected.x,expected.z); if (!chunk) throw new Error('Missing chunk');
   const rows=[];
   for(let x=0;x<16;x++)for(let y=-64;y<320;y++)for(let z=0;z<16;z++) {
    const pos={x,y,z};if(chunk.getBlockStateId(pos)===0)continue;
    const b=chunk.getBlock(pos);if(b.name==='air')continue;
    const props=b.getProperties(), states={};for(const key of Object.keys(props).sort())states[key]=String(props[key]);
    rows.push([expected.x*16+x,y,expected.z*16+z,'minecraft:'+b.name,states]);
   }
   const hash=crypto.createHash('sha256');for(const row of rows)hash.update(JSON.stringify(row)+'\n');
   if(rows.length!==expected.blocks||hash.digest('hex')!==expected.sha256)throw new Error('Independent readback mismatch at '+expected.x+','+expected.z);
   blocks+=rows.length;
  }
  console.log(JSON.stringify({reader:'prismarine-provider-anvil',target:'1.20.4',chunks:manifest.chunks.length,blocks,passed:true}));
 }finally{await anvil.close();}
}
main().catch(e=>{console.error(e);process.exitCode=1;});
