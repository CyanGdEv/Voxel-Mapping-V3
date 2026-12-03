import test from 'node:test';
import assert from 'node:assert/strict';
import {areaFeedback,buildFeedback} from '../src/build-feedback.js';
test('empty or collapsed areas cannot be built',()=>{for(const size of [[0,100],[100,0],[NaN,30],[.5,100]])assert.equal(areaFeedback(...size).valid,false);});
test('large area warning does not silently permit oversized worlds',()=>{assert.equal(areaFeedback(500,500).valid,true);assert.equal(areaFeedback(500,500).tone,'warning');assert.equal(areaFeedback(2000,2000).valid,false);assert.equal(areaFeedback(600,600,'legacy').valid,false);});
test('backend failure wins over a misleading stage label',()=>{const value=buildFeedback({type:'error',stage:'Export validated',message:'Chunk readback failed'});assert.equal(value.tone,'error');assert.equal(value.detail,'Chunk readback failed');assert.equal(value.title,'Build needs attention');});
test('success feedback distinguishes native exports and block evidence',()=>{assert.equal(buildFeedback({type:'complete',native_export:false}).title,'Block data saved');assert.equal(buildFeedback({type:'complete',native_export:true}).title,'World checked and saved');});
test('unknown stage detail is preserved and block batches invent no progress',()=>{assert.equal(buildFeedback({stage:'A new backend stage'}).detail,'A new backend stage');assert.equal(buildFeedback({type:'blocks',records:42}),null);assert.equal(buildFeedback({type:'paused'}).tone,'paused');});
