import test from 'node:test';
import assert from 'node:assert/strict';
import {overviewSpec,tileTransform} from '../src/overview-model.js';
test('whole area tile transforms',()=>{
 const s=overviewSpec({tile_size_m:8,sample_extent_m:[2000,2000],maximum_records:62500});
 assert.deepEqual(tileTransform(s,249,100,-250,88),{x:1996,y:100.5,z:1996,step:8,id:88});
 assert.throws(()=>tileTransform(s,250,100,-250,88));
 assert.throws(()=>overviewSpec({tile_size_m:1,sample_extent_m:[2000,2000],maximum_records:4000000}));
});
test('regional overview clips edge tiles and caps allocation',()=>{
 const s=overviewSpec({regional_preview:true,tile_size_m:32,sample_extent_m:[5008,5008],maximum_records:24649});
 assert.deepEqual(tileTransform(s,156,70,-157,2),{x:5000,y:70.5,z:5000,step:32,id:2,width:16,depth:16});
 assert.throws(()=>tileTransform(s,157,70,-157,2));
 assert.throws(()=>overviewSpec({tile_size_m:32,sample_extent_m:[5008,5008],maximum_records:24649}));
});
