// Local WebGL2 instanced renderer. No texture downloads, no synthetic blocks.
const MAX_BLOCKS=80000;
function color(name){
  if(name==="water")return [.20,.53,.82];
  if(name.includes("leaves")||name==="fern"||name==="short_grass")return [.30,.57,.17];
  if(name==="grass_block")return [.49,.70,.24];
  if(name.includes("dirt")||name.includes("log"))return [.44,.32,.20];
  if(name.includes("brick")&&!name.includes("stone"))return [.62,.30,.22];
  if(name.includes("white"))return [.90,.90,.85];
  if(name.includes("yellow"))return [.92,.76,.20];
  if(name.includes("sand"))return [.76,.68,.48];
  if(name.includes("black"))return [.20,.22,.24];
  if(name.includes("plank")||name.includes("fence"))return [.61,.45,.26];
  return [.53,.56,.54];
}
const vertex= "#version 300 es\n"+
"layout(location=0) in vec3 corner; layout(location=1) in float shade; layout(location=2) in vec3 offset; layout(location=3) in vec3 tint; uniform vec3 center; uniform vec2 fit; uniform float angle; out vec3 rgb; void main(){ vec3 p=corner+offset-center; float c=cos(angle),s=sin(angle); float x=c*p.x-s*p.z; float z=s*p.x+c*p.z; gl_Position=vec4(x*fit.x,(p.y*.87-z*.5)*fit.y,-(p.y*.5+z*.87)*fit.y*.6,1.); rgb=tint*shade; }";
const fragment="#version 300 es\nprecision mediump float; in vec3 rgb; out vec4 outColor; void main(){outColor=vec4(rgb,1.);}";
function shader(gl,type,src){let sh=gl.createShader(type);gl.shaderSource(sh,src);gl.compileShader(sh);if(!gl.getShaderParameter(sh,gl.COMPILE_STATUS)){gl.deleteShader(sh);throw Error("Voxel shader unavailable")}return sh}
function mesh(){let out=[];const faces=[
 [[0,1,0],[1,1,0],[1,1,1],[0,1,1],1],
 [[0,0,0],[0,0,1],[1,0,1],[1,0,0],.50],
 [[0,0,0],[0,1,0],[0,1,1],[0,0,1],.75],
 [[1,0,0],[1,0,1],[1,1,1],[1,1,0],.83],
 [[0,0,0],[1,0,0],[1,1,0],[0,1,0],.67],
 [[0,0,1],[0,1,1],[1,1,1],[1,0,1],.80]];
 for(const f of faces)for(const i of [0,1,2,0,2,3])out.push(...f[i],f[4]);return new Float32Array(out)}
export function validatePreview(p){
 if(!p||p.schema!==1||p.kind!=="composed_surface_sample"||!Array.isArray(p.blocks)||p.blocks.length>MAX_BLOCKS||p.rendered_blocks!==p.blocks.length||!Array.isArray(p.palette)||p.palette.length<2||!Array.isArray(p.size)||p.size.length!==3||!p.size.every((v,i)=>Number.isInteger(v)&&v>0&&v<=(i===1?384:96)))throw Error("Invalid real preview");
 for(const b of p.blocks)if(!Array.isArray(b)||b.length!==4||!b.every(Number.isInteger)||b[0]<0||b[0]>=p.size[0]||b[1]<0||b[1]>=p.size[1]||b[2]<0||b[2]>=p.size[2]||b[3]<=0||b[3]>=p.palette.length)throw Error("Invalid preview block");
 return p;
}
export class VoxelView{
 constructor(canvas,p){
  this.p=validatePreview(p);this.canvas=canvas;let gl=canvas.getContext("webgl2",{antialias:true,alpha:false});if(!gl)throw Error("WebGL2 is unavailable on this device.");this.gl=gl;
  let vs=shader(gl,gl.VERTEX_SHADER,vertex),fs=shader(gl,gl.FRAGMENT_SHADER,fragment),prog=gl.createProgram();gl.attachShader(prog,vs);gl.attachShader(prog,fs);gl.linkProgram(prog);gl.deleteShader(vs);gl.deleteShader(fs);if(!gl.getProgramParameter(prog,gl.LINK_STATUS))throw Error("Voxel renderer unavailable.");this.program=prog;
  this.vao=gl.createVertexArray();gl.bindVertexArray(this.vao);
  this.mesh=gl.createBuffer();gl.bindBuffer(gl.ARRAY_BUFFER,this.mesh);gl.bufferData(gl.ARRAY_BUFFER,mesh(),gl.STATIC_DRAW);
  gl.enableVertexAttribArray(0);gl.vertexAttribPointer(0,3,gl.FLOAT,false,16,0);gl.enableVertexAttribArray(1);gl.vertexAttribPointer(1,1,gl.FLOAT,false,16,12);
  let data=new Float32Array(p.blocks.length*6);for(let i=0;i<p.blocks.length;i++){let [x,y,z,id]=p.blocks[i];data.set([x,y,z,...color(p.palette[id])],i*6)}
  this.instances=gl.createBuffer();gl.bindBuffer(gl.ARRAY_BUFFER,this.instances);gl.bufferData(gl.ARRAY_BUFFER,data,gl.STATIC_DRAW);
  for(let loc of [2,3]){gl.enableVertexAttribArray(loc);gl.vertexAttribPointer(loc,3,gl.FLOAT,false,24,(loc-2)*12);gl.vertexAttribDivisor(loc,1)}
  gl.bindVertexArray(null);this.angle=.78;this.count=0;
 }
 draw(count,angle=this.angle){
  const gl=this.gl,c=this.canvas,p=this.p;if(gl.isContextLost())throw Error("Graphics context lost.");const d=Math.min(devicePixelRatio||1,1.5),w=Math.max(1,Math.floor(c.clientWidth*d)),h=Math.max(1,Math.floor(c.clientHeight*d));if(c.width!==w||c.height!==h){c.width=w;c.height=h}
  gl.viewport(0,0,w,h);gl.clearColor(.055,.105,.145,1);gl.clear(gl.COLOR_BUFFER_BIT|gl.DEPTH_BUFFER_BIT);gl.enable(gl.DEPTH_TEST);gl.disable(gl.CULL_FACE);gl.useProgram(this.program);gl.bindVertexArray(this.vao);
  let [sx,sy,sz]=p.size;let radius=Math.hypot(sx,sz)/2;let fit=1.65/Math.max(2*radius/(w/h),sy*.87+radius);gl.uniform3f(gl.getUniformLocation(this.program,"center"),sx/2,sy/2,sz/2);gl.uniform2f(gl.getUniformLocation(this.program,"fit"),fit*h/w,fit);gl.uniform1f(gl.getUniformLocation(this.program,"angle"),angle);
  this.angle=angle;this.count=Math.max(0,Math.min(p.blocks.length,Math.floor(count)));gl.drawArraysInstanced(gl.TRIANGLES,0,36,this.count);gl.bindVertexArray(null);return this.count
 }
 dispose(){const gl=this.gl;gl.deleteBuffer(this.instances);gl.deleteBuffer(this.mesh);gl.deleteVertexArray(this.vao);gl.deleteProgram(this.program)}
}
