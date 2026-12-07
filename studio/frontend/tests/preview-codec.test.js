import test from 'node:test';
import assert from 'node:assert/strict';
import {deflateSync} from 'node:zlib';
import {decodePage} from '../src/preview-codec.js';

test('compact sample preserves absolute native position and material',async()=>{
 const b=Buffer.alloc(8);b.writeInt16LE(3,0);b.writeInt16LE(-12,2);b.writeInt16LE(-5,4);b.writeUInt16LE(88,6);
 for(const compression of ['none','deflate']){
  const bytes=compression==='deflate'?deflateSync(b):b;
  const result=await decodePage({count:1,encoding:'i16-relative-v1',origin:[320,0,-401],compression,data:bytes.toString('base64')});
  assert.deepEqual([...new Int32Array(result)],[323,-12,-406,88]);
 }
});
test('reject oversized decompressed page',async()=>{
 await assert.rejects(()=>decodePage({count:1,encoding:'i16-relative-v1',origin:[0,0,0],compression:'deflate',data:deflateSync(Buffer.alloc(64)).toString('base64')}));
});
test('legacy page remains readable',async()=>{
 const b=Buffer.alloc(16);b.writeInt32LE(-2,0);b.writeInt32LE(3,4);b.writeInt32LE(-4,8);b.writeInt32LE(5,12);
 assert.deepEqual([...new Int32Array(await decodePage({count:1,data:b.toString('base64')}))],[-2,3,-4,5]);
});
