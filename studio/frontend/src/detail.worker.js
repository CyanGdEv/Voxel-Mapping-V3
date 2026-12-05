import {meshChunk} from './detail-model.js';
self.onmessage=({data:m})=>{
 try{const layers=meshChunk(m.buffer,m.palette);self.postMessage({key:m.key,epoch:m.epoch,layers},layers.flatMap(l=>Object.values(l).map(a=>a.buffer)));}
 catch(e){self.postMessage({key:m.key,epoch:m.epoch,error:e.message});}
};
