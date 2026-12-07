import {test} from 'node:test';
import assert from 'node:assert/strict';
import {VoxelWorld} from '../src/construction-model.js';
const palette=[{id:1,name:'stone_bricks',priority:40},{id:2,name:'gray_concrete',priority:20},{id:3,name:'water',priority:30}];
test('adjacent blocks remove hidden faces across chunk boundaries',()=>{
 const world=new VoxelWorld(palette);world.place(15,0,0,1);world.mesh('0,0,0');world.place(16,0,0,1);
 assert(world.dirty.has('0,0,0'));assert.equal(world.mesh('0,0,0').layers[0].faces,5);
 assert.equal(world.mesh('1,0,0').layers[0].faces,5);
});
test('export composition priorities and duplicate records preserve actual counts',()=>{
 const world=new VoxelWorld(palette);world.place(-1,-1,-1,2);world.place(-1,-1,-1,1);world.place(-1,-1,-1,3);world.place(-1,-1,-1,1);
 assert.equal(world.played,4);assert.equal(world.blocks,1);assert.equal(world.get(-1,-1,-1),1);
 assert.equal(world.mesh('-1,-1,-1').layers[0].faces,6);
});
test('water and solid boundaries keep opaque faces visible through liquid',()=>{
 const world=new VoxelWorld(palette);world.place(0,0,0,1);world.place(1,0,0,3);
 const mesh=world.mesh('0,0,0');assert.equal(mesh.layers[0].faces,6);assert.equal(mesh.layers[1].faces,5);
 assert(Math.max(...mesh.layers[1].position.filter((_,i)=>i%3===1))<1);
});
test('all 120001 records remain in the model, including those beyond the old cap',()=>{
 const world=new VoxelWorld(palette);
 for(let i=0;i<120001;i++)world.place(i%256,Math.floor(i/65536),Math.floor(i/256)%256,1);
 assert.equal(world.played,120001);assert.equal(world.blocks,120001);
 const i=120000;assert.equal(world.get(i%256,Math.floor(i/65536),Math.floor(i/256)%256),1);
});
test('meshed geometry includes placement times and exact cell centers',()=>{
 const world=new VoxelWorld(palette);world.place(2,3,4,1,12.5);
 const layer=world.mesh('0,0,0').layers[0];assert.equal(layer.born.length,24);
 assert(layer.born.every(v=>v===12.5));assert.deepEqual([...layer.center.slice(0,3)],[2.5,3.5,4.5]);
 assert.equal(layer.index.length,36);
});

test('full backend palette fits the atlas without clipping high material IDs',()=>{
  const world=new VoxelWorld([{id:1,name:'stone',priority:0},{id:88,name:'cobblestone_slab',priority:0}]);
  world.place(0,0,0,88);
  assert.equal(world.atlasSize,32);
  const mesh=world.mesh('0,0,0');
  assert.ok([...mesh.layers[0].uv].every(n=>n>=0&&n<=1));
});

test('native slab palette entries retain half-height and expose the adjacent upper face',()=>{
  const world=new VoxelWorld([{id:1,name:'stone',priority:0},{id:2,name:'white_wool_slab',priority:0}]);
  world.place(0,0,0,2);let mesh=world.mesh('0,0,0');
  const ys=[...mesh.layers[0].position].filter((_,i)=>i%3===1);
  assert.equal(Math.max(...ys),.5);
  world.place(1,0,0,1);mesh=world.mesh('0,0,0');
  assert.equal(mesh.layers[0].faces,11);
});
