const $ = id => document.getElementById(id);
const config = await fetch("/api/config").then(r => r.json());
const parkSelect = $("park");
const layers = [["Terrain","#88b943"],["Buildings","#a8a8a4"],["Paths & plazas","#c2a997"],["Trees & foliage","#4f8c30"],["Rides & structures","#b55040"],["Water","#3788c4"]];
let selected, view, custom = false, activeJob = null, animation = 0, printStart = 0;
function show(page) {
  document.querySelectorAll(".page").forEach(p => p.hidden = p.id !== page);
  if(page==="create") requestAnimationFrame(drawMap);
  if(page==="library") refresh();
  if(page==="home") requestAnimationFrame(()=>drawTerrain($("heroCanvas"),1));
}
document.querySelectorAll("[data-page]").forEach(b=>b.onclick=()=>show(b.dataset.page));
document.querySelector(".brand").onclick=e=>{e.preventDefault();show("home")};
config.parks.forEach(p=>{let o=document.createElement("option");o.value=p.id;o.textContent=p.name;parkSelect.append(o)});
layers.forEach(([name,color])=>{let l=document.createElement("label");l.className="layer";let s=document.createElement("span");s.className="swatch";s.style.background=color;let c=document.createElement("input");c.type="checkbox";c.checked=true;c.onchange=update; l.append(s,document.createTextNode(name),c);$("layers").append(l)});
function defaultLayers(){return [...$("layers").querySelectorAll("input")].every(x=>x.checked)}
function preset(){
  selected=[...config.parks.find(p=>p.id===parkSelect.value).bounds];
  let [w,s,e,n]=selected;view=[w-(e-w)*.4,s-(n-s)*.4,e+(e-w)*.4,n+(n-s)*.4];
  custom=false;sync();update();drawMap()
}
function sync(){["west","south","east","north"].forEach((id,i)=>$(id).value=selected[i].toFixed(5))}
function readBounds(){let b=["west","south","east","north"].map(id=>$(id).value.trim()===""?NaN:Number($(id).value));if(b.every(Number.isFinite)&&b[0]<b[2]&&b[1]<b[3]&&b[0]>=-180&&b[2]<=180&&b[1]>=-85&&b[3]<=85){selected=b;custom=true;update();drawMap()}else{$("createError").textContent="Enter a valid coordinate rectangle."}}
["west","south","east","north"].forEach(id=>$(id).onchange=readBounds);
function update(){
  let [w,s,e,n]=selected;let km2=(e-w)*111.32*Math.cos((s+n)/2*Math.PI/180)*(n-s)*111.32;
  $("area").textContent=km2.toFixed(2)+" km²";
  $("boundsStatus").textContent=custom?"Custom extent · preview only":"Approximate preset extent";
  $("generate").disabled=custom||!defaultLayers()||$("edition").value!=="bedrock";
  $("createError").textContent=$("generate").disabled?"Real generation currently supports the original park grid, default layers and Bedrock only.":"Public-source inspection build; premium data is not requested.";
}
function canvasSize(c){let r=c.getBoundingClientRect();let d=Math.min(devicePixelRatio||1,2);c.width=Math.max(1,Math.round(r.width*d));c.height=Math.max(1,Math.round(r.height*d));let g=c.getContext("2d");g.scale(d,d);return [g,r.width,r.height]}
function drawMap(){
  if($("create").hidden)return;
  let [g,W,H]=canvasSize($("map"));let [w,s,e,n]=view;
  let x=lon=>(lon-w)/(e-w)*W,y=lat=>(n-lat)/(n-s)*H;
  g.fillStyle="#203c46";g.fillRect(0,0,W,H);g.strokeStyle="#466573";g.fillStyle="#a8c5cd";g.font="11px monospace";
  for(let i=1;i<10;i++){g.beginPath();g.moveTo(W*i/10,0);g.lineTo(W*i/10,H);g.stroke();g.fillText((w+(e-w)*i/10).toFixed(4),W*i/10+3,H-8)}
  for(let i=1;i<8;i++){g.beginPath();g.moveTo(0,H*i/8);g.lineTo(W,H*i/8);g.stroke();g.fillText((n-(n-s)*i/8).toFixed(4),4,H*i/8-4)}
  let [a,b,c,d]=selected;g.fillStyle="#b5ed4420";g.strokeStyle="#b5ed44";g.lineWidth=3;g.fillRect(x(a),y(d),x(c)-x(a),y(b)-y(d));g.strokeRect(x(a),y(d),x(c)-x(a),y(b)-y(d));g.fillStyle="#b5ed44";for(let lon of [a,c])for(let lat of [b,d])g.fillRect(x(lon)-4,y(lat)-4,8,8);
}
let drag;
function geo(e){let r=$("map").getBoundingClientRect(),u=Math.max(0,Math.min(1,(e.clientX-r.left)/r.width)),v=Math.max(0,Math.min(1,(e.clientY-r.top)/r.height));return [view[0]+u*(view[2]-view[0]),view[3]-v*(view[3]-view[1])]}
$("map").onpointerdown=e=>{drag=geo(e);$("map").setPointerCapture(e.pointerId)};
$("map").onpointermove=e=>{if(!drag)return;let [x,y]=geo(e);if(Math.abs(x-drag[0])<.00001||Math.abs(y-drag[1])<.00001)return;selected=[Math.min(x,drag[0]),Math.min(y,drag[1]),Math.max(x,drag[0]),Math.max(y,drag[1])];custom=true;sync();update();drawMap()};
$("map").onpointerup=$("map").onpointercancel=()=>drag=null;
parkSelect.onchange=$("resetBounds").onclick=preset;$("edition").onchange=update;
const N=100,columns=[];
for(let x=0;x<N;x++)for(let z=0;z<N;z++){let river=Math.abs(x-50-10*Math.sin(z*.09))<5;let h=river?2:Math.max(3,Math.floor(5+3*Math.sin(x*.10)+2*Math.cos(z*.13)+2*Math.sin((x+z)*.08)));let path=Math.abs(z-55)<2||Math.abs(x-23)<2;let building=!river&&!path&&x>64&&x<85&&z>22&&z<42&&((x%11)<7&&(z%10)<6);let tree=!river&&!path&&!building&&(x*17+z*31)%43===0;columns.push({x,z,h,river,path,building,tree})}
columns.sort((a,b)=>a.x+a.z-b.x-b.z||a.x-b.x);
function polygon(g,pts,color){g.beginPath();pts.forEach(([x,y],i)=>i?g.lineTo(x,y):g.moveTo(x,y));g.closePath();g.fillStyle=color;g.fill()}
function cube(g,x,y,s,h,colors){polygon(g,[[x-s,y],[x,y+s/2],[x,y+s/2+h],[x-s,y+h]],colors[1]);polygon(g,[[x,y+s/2],[x+s,y],[x+s,y+h],[x,y+s/2+h]],colors[2]);polygon(g,[[x,y-s/2],[x+s,y],[x,y+s/2],[x-s,y]],colors[0])}
function drawTerrain(c,progress){
  let [g,W,H]=canvasSize(c);let sky=g.createLinearGradient(0,0,0,H);sky.addColorStop(0,"#19374a");sky.addColorStop(1,"#101d27");g.fillStyle=sky;g.fillRect(0,0,W,H);
  let size=Math.min(W/(N*2.12),H/(N*1.22)),cx=W/2,cy=H*.11,blocks=0, limit=Math.floor(columns.length*progress);
  for(let i=0;i<limit;i++){let p=columns[i],x=cx+(p.x-p.z)*size,y=cy+(p.x+p.z)*size*.5-p.h*size*.65;let colors=p.river?["#4daadd","#2e7299","#205572"]:p.path?["#bdafa0","#786e60","#5e554a"]:[(p.x+p.z)%3===0?"#8cba45":"#78a63b","#65783c","#465632"];cube(g,x,y,size,p.h*size*.65,colors);blocks+=p.h;
    if(p.building){cube(g,x,y-4*size*.65,size,4*size*.65,["#c7beb0","#888278","#6a665e"]);blocks+=4}
    if(p.tree){cube(g,x,y-2*size,size*.24,2*size,["#98734b","#735333","#594127"]);cube(g,x,y-2.6*size,size*.85,size,["#7bb43c","#4c822b","#356321"]);blocks+=3}
  }
  return blocks
}
function startPrint(job=null){activeJob=job;show("print");$("printTitle").textContent=job?"Generating world · local build":"World printing preview";$("actualStatus").textContent=job?"Real build runs separately. Animation uses illustrative geometry.":"Illustrative terrain — not reconstructed geography.";$("download").hidden=true;replay()}
function frame(t){let p=Math.min(1,(t-printStart)/16000);let eased=p*p*(3-2*p);$("count").textContent=drawTerrain($("printCanvas"),eased).toLocaleString();$("printProgress").value=p*100;$("printStage").textContent=p===1?"DEMO PREVIEW COMPLETE":"DEMO · PRINTING VOXEL TERRAIN";if(p<1&&!$("print").hidden)animation=requestAnimationFrame(frame)}
function replay(){cancelAnimationFrame(animation);printStart=performance.now();if(matchMedia("(prefers-reduced-motion: reduce)").matches){frame(printStart+16000)}else animation=requestAnimationFrame(frame)}
$("demo").onclick=()=>startPrint();$("replay").onclick=replay;$("skip").onclick=()=>{cancelAnimationFrame(animation);frame(printStart+16000)};
$("generate").onclick=async()=>{let b=$("generate");b.disabled=true;try{let r=await fetch("/api/jobs",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({park:parkSelect.value,edition:$("edition").value,custom_bounds:custom,default_layers:defaultLayers(),public_only:true})});let j=await r.json();if(!r.ok)throw Error(j.error);startPrint(j.id)}catch(e){$("createError").textContent=e.message}finally{b.disabled=custom||!defaultLayers()||$("edition").value!=="bedrock"}};
function downloadLink(j){return "/api/jobs/"+encodeURIComponent(j.id)+"/download"}
async function refresh(){
  try{let r=await fetch("/api/jobs");if(!r.ok)throw Error("Local server unavailable");let jobs=await r.json();$("jobs").replaceChildren();for(let j of jobs.reverse()){let a=document.createElement("div");a.className="world";let info=document.createElement("div");let name=config.parks.find(p=>p.id===j.park)?.name||j.park;info.textContent=name+" — "+j.status+(j.message?" · "+j.message:"");a.append(info);if(j.status==="complete"){let link=document.createElement("a");link.className="download primary";link.href=downloadLink(j);link.textContent="Export";a.append(link)}$("jobs").append(a)}
    if(!jobs.length)$("jobs").textContent="No worlds generated this session.";
    let j=jobs.find(x=>x.id===activeJob);if(j){$("actualStatus").textContent=j.status==="complete"?"Verified Bedrock export ready · "+JSON.stringify(j.chunks)+" chunks":j.status==="failed"?j.message:"Actual generation: "+j.status+" · exact block progress not available.";$("download").hidden=j.status!=="complete";if(j.status==="complete")$("download").href=downloadLink(j)}
  }catch(e){if(activeJob)$("actualStatus").textContent="Cannot read local build status. Check the server."}
}
$("keyStatus").textContent=config.premium_env_present?"OS key environment variable present (not validated).":"No OS key environment variable detected.";
for(let id of ["budget","daily"]){let v=localStorage.getItem("studio-draft-"+id);if(v!==null)$(id).value=v}
$("save").onclick=()=>{if(["budget","daily"].every(id=>$(id).checkValidity()&&Number($(id).value)>0)){for(let id of ["budget","daily"])localStorage.setItem("studio-draft-"+id,$(id).value);$("saved").textContent="Draft limits saved locally. Not enforced yet."}else $("saved").textContent="Enter positive whole-number request limits."};
window.addEventListener("resize",()=>{drawMap();if(!$("home").hidden)drawTerrain($("heroCanvas"),1)});
preset();show("home");refresh();setInterval(refresh,3000);
