import test from 'node:test';
import assert from 'node:assert/strict';
import {overviewSpec,tileTransform} from '../src/overview-model.js';
test('whole area tile transforms',()=>{
 const s=overviewSpec({tile_size_m:8,sample_extent_m:[2000,2000],maximum_records:62500});
 assert.deepEqual(tileTransform(s,249,100,-250,88),{x:1996,y:100.5,z:1996,step:8,id:88});
 assert.throws(()=>tileTransform(s,250,100,-250,88));
 assert.throws(()=>overviewSpec({tile_size_m:1,sample_extent_m:[2000,2000],maximum_records:4000000}));
});
