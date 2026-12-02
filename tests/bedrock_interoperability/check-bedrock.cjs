// Independent native storage + Prismarine subchunk/NBT decoding and game registry.
// Does not import any Python writer, codec, palette or C ABI wrapper.
const fs=require('node:fs'),path=require('node:path'),os=require('node:os'),crypto=require('node:crypto'),assert=require('node:assert/strict');
function reader(){
  try{return require('leveldb-zlib').LevelDB;}catch(original){
    // Upstream searches prebuilds by kernel major, which is not an N-API ABI.
    // Try shipped binaries for this OS/CPU; require() still verifies real linkage.
    const root=path.dirname(require.resolve('leveldb-zlib/package.json'));
    for(const name of fs.readdirSync(path.join(root,'prebuilds')).filter(n=>n.startsWith(process.platform+'-')&&n.endsWith('-'+process.arch))){
      try{
        const binding=require(path.join(root,'prebuilds',name,'node-leveldb.node'));
        require.cache[require.resolve(path.join(root,'binding.js'))]={exports:binding};
        return require('leveldb-zlib').LevelDB;
      }catch(error){}
    }
    throw original;
  }
}
const LevelDB=reader();
const registry=require('minecraft-data')('bedrock_1.20.50');
const Block=require('prismarine-block')(registry);
const SubChunk=require('prismarine-chunk/src/bedrock/1.18/SubChunk');
const nbt=require('prismarine-nbt');
const catalog=new Set(registry.blockStates.map(entry=>key('minecraft:'+entry.name,entry.states)));
function sorted(value){if(Array.isArray(value))return value.map(sorted);if(value&&typeof value==='object')return Object.fromEntries(Object.keys(value).sort().map(k=>[k,sorted(value[k])]));return value;}
function key(name,states){return JSON.stringify([name,sorted(states)]);}
function digest(rows){
 rows.sort((a,b)=>a[0]-b[0]||a[1]-b[1]||a[2]-b[2]);const hash=crypto.createHash('sha256');
 for(const row of rows)hash.update(JSON.stringify(sorted(row))+'\n');return hash.digest('hex');
}
async function main(){
 const world=path.resolve(process.argv[2]);
 const manifest=JSON.parse(fs.readFileSync(path.join(world,'voxel-mapper-export.json')));
 assert.equal(manifest.edition,'bedrock');assert.equal(manifest.target_version,'1.20.50');
 const level=fs.readFileSync(path.join(world,'level.dat'));
 assert.equal(level.readUInt32LE(0),10);assert.equal(level.readUInt32LE(4),level.length-8);
 const parsed=await nbt.parse(level.subarray(8),'little');assert.equal(nbt.simplify(parsed.parsed).StorageVersion,10);
 // Snapshot so the independent engine cannot update published housekeeping files.
 const temp=fs.mkdtempSync(path.join(os.tmpdir(),'voxel-independent-bedrock-'));
 fs.cpSync(path.join(world,'db'),path.join(temp,'db'),{recursive:true});
 const db=new LevelDB(path.join(temp,'db'),{createIfMissing:false,compression:4});
 let total=0,secondary=0;
 try{
  await db.open();
  for(const expected of manifest.chunks){
   const prefix=Buffer.alloc(8);prefix.writeInt32LE(expected.x);prefix.writeInt32LE(expected.z,4);
   const version=await db.get(Buffer.concat([prefix,Buffer.from([0x2c])]));assert.equal(version[0],40);
   const rows=[[],[]];
   for(const sy of expected.sections){
    const suffix=Buffer.from([0x2f,sy&255]);const encoded=await db.get(Buffer.concat([prefix,suffix]));assert(encoded,'Missing subchunk');
    const sub=new SubChunk(registry,Block,{y:sy});sub.decode(0,encoded);assert.equal((sub.y<<24)>>24,sy); // Reader exposes the stored signed byte as unsigned.
    for(let layer=0;layer<sub.palette.length;layer++){
     for(const value of sub.palette[layer])assert(catalog.has(key(value.name,value.states)),'Unknown game state: '+key(value.name,value.states));
     for(let x=0;x<16;x++)for(let y=0;y<16;y++)for(let z=0;z<16;z++){
      const entry=sub.getPaletteEntry(layer,x,y,z);if(entry.name==='minecraft:air')continue;
      rows[layer].push([expected.x*16+x,sy*16+y,expected.z*16+z,entry.name,entry.states]);
     }
    }
   }
   assert.equal(rows[0].length,expected.blocks);assert.equal(digest(rows[0]),expected.primary_sha256);
   assert.equal(rows[1].length,expected.secondary_blocks);assert.equal(digest(rows[1]),expected.secondary_sha256);
   total+=rows[0].length;secondary+=rows[1].length;
  }
  console.log(JSON.stringify({passed:true,reader:'leveldb-zlib + prismarine-chunk + minecraft-data',version:'1.20.50',chunks:manifest.chunks.length,blocks:total,secondary_blocks:secondary}));
 }finally{await db.close();fs.rmSync(temp,{recursive:true,force:true});}
}
main().catch(error=>{console.error(error);process.exitCode=1;});
