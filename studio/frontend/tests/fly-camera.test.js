import test from 'node:test';
import assert from 'node:assert/strict';
import {movement} from '../src/fly-camera.js';
test('flight is yaw-relative, normalized and time bounded',()=>{
 const k=(...names)=>new Set(names);
 assert.deepEqual(movement(k('KeyW'),0,.1,20),[0,0,-2]);
 const rotated=movement(k('KeyW'),Math.PI/2,.1,20);
 assert.ok(Math.abs(rotated[0]+2)<1e-9&&Math.abs(rotated[2])<1e-9);
 assert.ok(Math.abs(Math.hypot(...movement(k('KeyW','KeyD','Space'),0,1,20))-2)<1e-9);
 assert.equal(movement(k('Space','ShiftLeft'),0,.1,20)[1],8);
 assert.deepEqual(movement(k('KeyW','KeyS'),0,.1,20),[0,0,0]);
});
