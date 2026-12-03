import {VoxelWorld} from './construction-model.js';
let world,job,queue=[],head=0,received=0,carry=0;
self.onmessage=({data})=>{
 try{
  if(data.type==='reset'){job=data.job;world=new VoxelWorld(data.palette);queue=[];head=0;received=0;carry=0;return;}
  if(data.job!==job||!world)return;
  if(data.type==='batch'){const cells=new Int32Array(data.buffer);queue.push({cells,at:0});received+=cells.length/4;return;}
  if(data.type!=='tick')return;
  const start=performance.now();
  if(!data.paused){
    carry=Math.min(8192,carry+data.speed*data.dt);
    const allowance=Math.min(8192,Math.floor(carry));let played=0;
    while(played<allowance&&head<queue.length){
      const batch=queue[head],i=batch.at;
      // Reflection maps voxel cells to the exact native Minecraft X/Z positions.
      world.place(batch.cells[i],batch.cells[i+1],-batch.cells[i+2]-1,batch.cells[i+3],data.now);
      batch.at+=4;played++;
      if(batch.at===batch.cells.length){head++;if(head>16){queue=queue.slice(head);head=0;}}
      if((played&127)===0&&performance.now()-start>6)break;
    }
    carry-=played;
    let meshed=0;
    for(const key of world.dirty){
      const mesh=world.mesh(key);const transfer=[];
      for(const layer of mesh.layers)for(const field of ['position','normal','uv','center','born','index'])transfer.push(layer[field].buffer);
      self.postMessage({type:'mesh',job,...mesh},transfer);
      if(++meshed>=4||performance.now()-start>12)break;
    }
  }
  self.postMessage({type:'status',job,played:world.played,blocks:world.blocks,received,meshing:world.dirty.size,bounds:world.bounds,sections:world.sections.size});
 }catch(error){self.postMessage({type:'error',job,message:error.message});}
};
