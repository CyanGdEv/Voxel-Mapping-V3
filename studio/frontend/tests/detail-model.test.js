import test from 'node:test';
import assert from 'node:assert/strict';
import {wantedChunks,meshChunk} from '../src/detail-model.js';
const palette=[{id:1,name:'air'},{id:2,name:'stone'},{id:3,name:'water'}];
test('camera priority and world boundaries',()=>{
 assert.equal(wantedChunks(16,16,5,5).length,9);
 assert.deepEqual(wantedChunks(0,0,5,5).map(c=>c.key),['0,0','1,0','0,1','1,1']);
 assert.equal(wantedChunks(-1,0,5,5).length,0);
});
test('native block geometry and neighbor halo',()=>{
 const v=new Uint16Array(18*384*18),set=(x,y,z,id)=>v[(x*384+y)*18+z]=id;
 set(1,64,1,1);
 let layers=meshChunk(v.buffer,palette);assert.equal(layers[0].index.length,36);
 set(0,64,1,1);layers=meshChunk(v.buffer,palette);assert.equal(layers[0].index.length,30);
 assert.equal(Math.min(...layers[0].position),0);
});
