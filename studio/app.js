import {VoxelView} from "/voxel-view.js";
const $ = id => document.getElementById(id);
const config = await fetch("/api/config").then(r => r.json());
const parkSelect = $("park");
const layers = [["Terrain","#88b943"],["Buildings","#a8a8a4"],["Paths & plazas","#c2a997"],["Trees & foliage","#4f8c30"],["Rides & structures","#b55040"],["Water","#3788c4"]];
let validated=null;
let selected, view, custom = false, activeJob = null, animation = 0, printStart = 0;
function show(page) {
  document.querySelectorAll(".page").forEach(p => p.hidden = p.id !== page);
  if(page==="create") requestAnimationFrame(drawMap);
  if(page==="library") refresh();
  if(page==="settings"||page==="create")readSettings();
  if(page==="print"&&realView)requestAnimationFrame(()=>realView?.draw(realView.count));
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
  premiumApproved=null;$("costAck").checked=false;
  validated=null;
  $("planResult").textContent="";
  let [w,s,e,n]=selected;let km2=(e-w)*111.32*Math.cos((s+n)/2*Math.PI/180)*(n-s)*111.32;
  $("area").textContent=km2.toFixed(2)+" km²";
  $("boundsStatus").textContent=custom?"Custom extent · experimental public inspection":"Approximate preset extent";
  enableGenerate();
  $("createError").textContent=premiumSelected()?"Private premium preset: obtain a fresh quote and confirm the cap.":custom?"Validate this extent first. Experimental public inspection omits inferred buildings, foliage and rides.":"Public-source inspection build; premium data is not requested.";
}
let premiumApproved=null;
function premiumSelected(){return config.premium_enabled&&$('premiumMode').checked}
function enableGenerate(){
  const paid=premiumSelected();
  $("publicCost").textContent=paid?(premiumApproved?gbp(premiumApproved)+" max authorised":"Quote required"):"£0.00";
  $("publicCostBasis").textContent=paid?"Conservative premium reserve limit, not a predicted invoice.":"Public-source generation makes no OS premium feature requests.";
  if(paid){
    $('generate').disabled=custom||!defaultLayers()||$('edition').value!=='bedrock'||!premiumApproved||!$('privateAck').checked||!$('costAck').checked||!$('premiumCap').value.trim()||!$('premiumCap').checkValidity()||Math.round(Number($('premiumCap').value)*100)>premiumApproved;
    $('generate').textContent='Generate private premium world';return;
  }
  $("generate").disabled=(custom&&(!validated||!$("experimentalAck").checked))||!defaultLayers()||$("edition").value!=="bedrock";
  $("generate").textContent=custom?"Generate custom area (experimental)":"Generate Bedrock world";
}
function canvasSize(c){let r=c.getBoundingClientRect();let d=Math.min(devicePixelRatio||1,2);c.width=Math.max(1,Math.round(r.width*d));c.height=Math.max(1,Math.round(r.height*d));let g=c.getContext("2d");g.scale(d,d);return [g,r.width,r.height]}
const tiles=new Map();
const merc=lat=>Math.log(Math.tan(Math.PI/4+Math.max(-85,Math.min(85,lat))*Math.PI/360));
const inv=y=>Math.atan(Math.sinh(y))*180/Math.PI;
function projection(W,H){
  let [w,s,e,n]=view;
  return {x:lon=>(lon-w)/(e-w)*W,y:lat=>(merc(n)-merc(lat))/(merc(n)-merc(s))*H,
          lon:x=>w+x/W*(e-w),lat:y=>inv(merc(n)-y/H*(merc(n)-merc(s)))}
}
function drawMap(){
  if($("create").hidden)return;
  let [g,W,H]=canvasSize($("map"));if(!W||!H)return;
  let [w,s,e,n]=view, P=projection(W,H),{x,y}=P;
  g.fillStyle="#203c46";g.fillRect(0,0,W,H);
  let failed=0,drawn=0;
  if(config.tile_url){
    const zx=Math.log2(360*W/(256*(e-w))),zy=Math.log2(2*Math.PI*H/(256*(merc(n)-merc(s))));
    const z=Math.max(1,Math.min(18,Math.floor(Math.min(zx,zy))));
    const count=2**z, tx=lon=>(lon+180)/360*count,ty=lat=>(1-merc(lat)/Math.PI)/2*count;
    for(let i=Math.max(0,Math.floor(tx(w)));i<Math.min(count,Math.ceil(tx(e)));i++)for(let j=Math.max(0,Math.floor(ty(n)));j<Math.min(count,Math.ceil(ty(s)));j++){
      let url=config.tile_url.replace("{z}",z).replace("{x}",i).replace("{y}",j),entry=tiles.get(url);
      if(!entry){if(tiles.size>=128)tiles.delete(tiles.keys().next().value);entry={img:new Image(),state:"loading"};tiles.set(url,entry);entry.img.onload=()=>{entry.state="ready";requestAnimationFrame(drawMap)};entry.img.onerror=()=>{entry.state="failed";requestAnimationFrame(drawMap)};entry.img.src=url}
      if(entry.state==="ready"){let x0=x(i/count*360-180),x1=x((i+1)/count*360-180),y0=y(inv(Math.PI*(1-2*j/count))),y1=y(inv(Math.PI*(1-2*(j+1)/count)));g.drawImage(entry.img,x0,y0,x1-x0,y1-y0);drawn++}else if(entry.state==="failed")failed++;
    }
  }
  $("mapLabel").textContent=!config.tile_url?"COORDINATE PREVIEW · PROVIDER NOT CONFIGURED":failed?"MAP TILE ERROR · CHECK PROVIDER":drawn?"LIVE MAP · DRAG TO SELECT":"LOADING MAP";
  if(!drawn){g.strokeStyle="#466573";g.fillStyle="#a8c5cd";g.font="11px monospace";
    for(let i=1;i<10;i++){g.beginPath();g.moveTo(W*i/10,0);g.lineTo(W*i/10,H);g.stroke();g.fillText(P.lon(W*i/10).toFixed(4),W*i/10+3,H-8)}
    for(let i=1;i<8;i++){g.beginPath();g.moveTo(0,H*i/8);g.lineTo(W,H*i/8);g.stroke();g.fillText(P.lat(H*i/8).toFixed(4),4,H*i/8-4)}}
  let [a,b,c,d]=selected;g.fillStyle="#b5ed4420";g.strokeStyle="#b5ed44";g.lineWidth=3;g.fillRect(x(a),y(d),x(c)-x(a),y(b)-y(d));g.strokeRect(x(a),y(d),x(c)-x(a),y(b)-y(d));g.fillStyle="#b5ed44";for(let lon of [a,c])for(let lat of [b,d])g.fillRect(x(lon)-4,y(lat)-4,8,8);
}
function changeView(scale,dx=0,dy=0){
  let [w,s,e,n]=view,cx=(w+e)/2+dx*(e-w),cy=(s+n)/2+dy*(n-s),a=Math.min(30,Math.max(.0005,(e-w)*scale))/2,b=Math.min(15,Math.max(.0005,(n-s)*scale))/2;
  cx=Math.max(-180+a,Math.min(180-a,cx));cy=Math.max(-85+b,Math.min(85-b,cy));view=[cx-a,cy-b,cx+a,cy+b];drawMap();
}
$("zoomIn").onclick=()=>changeView(.5);$("zoomOut").onclick=()=>changeView(2);
$("panLeft").onclick=()=>changeView(1,-.35,0);$("panRight").onclick=()=>changeView(1,.35,0);
$("panUp").onclick=()=>changeView(1,0,.35);$("panDown").onclick=()=>changeView(1,0,-.35);
$("attribution").textContent=config.map_attribution||"";
async function post(path,body){let r=await fetch(path,{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(body)}),data=await r.json();if(!r.ok)throw Error(data.error||"Request failed");return data}
$("searchBtn").disabled=!config.search_enabled;
$("providerStatus").textContent=(config.tile_url?"Map provider configured":"Map provider missing")+" · "+(config.search_enabled?"Search provider configured":"Search provider missing");
if(!config.search_enabled)$("searchResults").textContent="Configure a search provider in the local environment.";
$("searchForm").onsubmit=async e=>{e.preventDefault();if(!config.search_enabled)return;let box=$("searchResults");box.textContent="Searching…";$("searchBtn").disabled=true;try{let results=await post("/api/search",{query:$("query").value});box.replaceChildren();if(!results.length)box.textContent="No results.";for(let result of results){let b=document.createElement("button");b.textContent=result.name;b.onclick=()=>{let lon=result.lon,lat=result.lat;selected=[Math.max(-180,lon-.004),Math.max(-85,lat-.003),Math.min(180,lon+.004),Math.min(85,lat+.003)];view=[Math.max(-180,lon-.009),Math.max(-85,lat-.007),Math.min(180,lon+.009),Math.min(85,lat+.007)];custom=true;sync();update();drawMap()};box.append(b)}let attribution=document.createElement("small");attribution.textContent="Search results: configured geocoder / © OpenStreetMap contributors where applicable";box.append(attribution)}catch(err){box.textContent=err.message}finally{$("searchBtn").disabled=false}};
$("experimentalAck").onchange=enableGenerate;
$("datum").onclick=async()=>{let b=$("datum");b.disabled=true;$("planResult").textContent="Preparing UK datum grid…";try{await post("/api/datum",{});$("planResult").textContent="Datum grid ready. Validate the selected extent."}catch(err){$("planResult").textContent=err.message}finally{b.disabled=false}};
$("plan").onclick=async()=>{let snapshot=JSON.stringify(selected);validated=null;enableGenerate();$("planResult").textContent="Validating…";try{let p=await post("/api/plan",{bounds:selected});if(snapshot!==JSON.stringify(selected))return;if(p.status==="planned")validated=p;$("planResult").textContent=p.status==="planned"?p.width_m+" × "+p.height_m+" m · "+p.chunks.toLocaleString()+" chunks · "+p.reason:p.reason;enableGenerate()}catch(err){$("planResult").textContent=err.message}};
let drag;
function geo(e){let r=$("map").getBoundingClientRect(),u=Math.max(0,Math.min(1,(e.clientX-r.left)/r.width)),v=Math.max(0,Math.min(1,(e.clientY-r.top)/r.height));let p=projection(r.width,r.height);return [p.lon(u*r.width),p.lat(v*r.height)]}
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
let realView=null, previewLoading=false, previewAttempted=false, skipRequested=false;
function clearView(){if(realView){realView.dispose();realView=null}}
function startPrint(job=null){
  cancelAnimationFrame(animation);clearView();activeJob=job;previewLoading=false;previewAttempted=false;skipRequested=false;
  show("print");$("printTitle").textContent=job?"Generating world · local build":"World printing demo";
  $("actualStatus").textContent=job?"Waiting for actual reconstructed geometry.":"Illustrative terrain — not reconstructed geography.";
  $("download").hidden=true;$("requestCount").textContent="";$("printCanvas").hidden=!!job;$("realCanvas").hidden=true;$("previewWaiting").hidden=!job;
  $("previewWaiting").textContent="Preparing your location…";$("previewDetail").textContent=job?"The 16-second reveal begins when the real chunk sample is ready.":"Procedural demonstration; not a generated world.";
  $("count").textContent="0";$("countLabel").textContent=job?" rendered sample blocks":" demonstration blocks";$("printProgress").value=0;$("printStage").textContent=job?"WAITING FOR GEOMETRY":"DEMO TERRAIN";
  $("skip").disabled=!!job;$("replay").disabled=!!job;if(!job)replay();else refresh();
}
function frame(t){
  let p=Math.max(0,Math.min(1,(t-printStart)/16000));let eased=p*p*(3-2*p);
  if(realView){
    try{
      const reveal=Math.min(1,eased/0.88),count=Math.floor(realView.p.rendered_blocks*reveal);
      let angle=.78+Math.max(0,(p-.75)/.25)*.50;
      $("count").textContent=realView.draw(count,angle).toLocaleString();
      $("printStage").textContent=p===1?"REAL GEOMETRY · PREVIEW COMPLETE":"PRINTING ACTUAL SAMPLE";
    }catch(err){$("previewDetail").textContent=err.message;cancelAnimationFrame(animation);return}
  }else if(!activeJob){
    $("count").textContent=drawTerrain($("printCanvas"),eased).toLocaleString();
    $("printStage").textContent=p===1?"DEMO PREVIEW COMPLETE":"DEMO · PRINTING VOXEL TERRAIN";
  }else return;
  $("printProgress").value=p*100;
  if(p<1&&!$("print").hidden)animation=requestAnimationFrame(frame)
}
function replay(){
  if(activeJob&&!realView)return;
  cancelAnimationFrame(animation);printStart=performance.now();
  if(matchMedia("(prefers-reduced-motion: reduce)").matches||skipRequested){frame(printStart+16000);skipRequested=false}else animation=requestAnimationFrame(frame)
}
async function loadRealPreview(job){
  if(previewAttempted||previewLoading||activeJob!==job.id)return;
  previewLoading=true;previewAttempted=true;
  try{
    let r=await fetch("/api/jobs/"+encodeURIComponent(job.id)+"/preview");if(!r.ok)throw Error("Real preview unavailable.");let p=await r.json();
    if(activeJob!==job.id)return;
    realView=new VoxelView($("realCanvas"),p);
    $("realCanvas").hidden=false;$("previewWaiting").hidden=true;$("printCanvas").hidden=true;
    $("previewDetail").textContent="Real composed sample · "+p.sample_chunks+" of "+p.total_chunks+" chunks · "+p.size[0]+" × "+p.size[2]+" m · "+p.sample_non_air_blocks.toLocaleString()+" non-air blocks in sample; "+p.rendered_blocks.toLocaleString()+" exposed blocks animated. Colours and block shapes simplified.";
    $("skip").disabled=false;$("replay").disabled=false;
    if(!$("print").hidden)replay();
  }catch(err){if(activeJob===job.id){$("previewWaiting").hidden=false;$("previewWaiting").textContent=err.message;$("previewDetail").textContent="World generation is independent of preview rendering."}}
  finally{if(activeJob===job.id)previewLoading=false}
}
$("demo").onclick=()=>startPrint();$("replay").onclick=replay;$("skip").onclick=()=>{cancelAnimationFrame(animation);frame(printStart+16000)};
$("generate").onclick=async()=>{let b=$("generate");b.disabled=true;try{let r=await fetch("/api/jobs",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({park:parkSelect.value,edition:$("edition").value,custom_bounds:custom,default_layers:defaultLayers(),public_only:!premiumSelected(),premium:premiumSelected(),approved_pence:premiumSelected()?Math.round(Number($('premiumCap').value)*100):null,private_use_ack:$('privateAck').checked,cost_ack:$('costAck').checked,bounds:selected,expected_grid:validated?.bounds_bng,experimental_ack:$("experimentalAck").checked})});let j=await r.json();if(!r.ok)throw Error(j.error);startPrint(j.id)}catch(e){$("createError").textContent=e.message}finally{enableGenerate()}};
function downloadLink(j){return "/api/jobs/"+encodeURIComponent(j.id)+"/download"}
async function refresh(){
  try{let r=await fetch("/api/jobs");if(!r.ok)throw Error("Local server unavailable");let jobs=await r.json();$("jobs").replaceChildren();for(let j of jobs.reverse()){let a=document.createElement("div");a.className="world";let info=document.createElement("div");let name=config.parks.find(p=>p.id===j.park)?.name||j.park;info.textContent=name+(j.premium?" · PRIVATE PREMIUM":"")+" — "+j.status+(j.cost?" · OS reserve "+gbp(j.cost.reserved_pence):"")+(j.message?" · "+j.message:"");a.append(info);if(j.status==="complete"){let link=document.createElement("a");link.className="download primary";link.href=downloadLink(j);link.textContent=j.premium?"Export for private use":"Export";a.append(link)}$("jobs").append(a)}
    if(!jobs.length)$("jobs").textContent="No worlds generated this session.";
    let j=jobs.find(x=>x.id===activeJob);if(j){$("requestCount").textContent=j.requests?j.requests.used+" / "+j.requests.cap+" HTTP attempts reserved for generation · OS premium reserve "+gbp(j.cost?.reserved_pence):"";if(j.preview_ready&&!$("print").hidden)loadRealPreview(j);else if((j.preview_unavailable||j.status==="failed"||j.status==="complete")&&!realView&&!previewLoading&&!j.preview_ready){$("previewWaiting").textContent="No real preview available for this build.";$("previewDetail").textContent="Export status is separate from visualization."}$("actualStatus").textContent=j.status==="complete"?"Verified Bedrock export ready · "+JSON.stringify(j.chunks)+" chunks":j.status==="failed"?j.message:"Actual generation: "+(j.stage?j.stage.replaceAll("_"," "):j.status)+" · exact block progress not available.";$("download").hidden=j.status!=="complete";if(j.status==="complete"){$("download").href=downloadLink(j);$("download").textContent=j.premium?"Export verified private Bedrock world":"Export verified Bedrock world"}}
  }catch(e){if(activeJob)$("actualStatus").textContent="Cannot read local build status. Check the server."}
}
const gbp=p=>p==null?"Unknown":new Intl.NumberFormat("en-GB",{style:"currency",currency:"GBP"}).format(p/100);
let moneyMonth=null;
$("premiumOptions").hidden=!config.premium_enabled;
$("premiumAvailability").textContent=config.premium_enabled?"Experimental private preset mode available. No paid requests are sent by the estimator.":"Premium generation is off by default; enable locally only after reviewing licence and testing.";
$("premiumMode").onchange=()=>{premiumApproved=null;$("costAck").checked=false;enableGenerate()};
for(const id of ["privateAck","costAck"])$(id).onchange=enableGenerate;
$("premiumCap").oninput=()=>{$("costAck").checked=false;enableGenerate()};
$("premiumQuote").onclick=async()=>{try{
  let q=await post("/api/premium/quote",{});premiumApproved=q.enabled?q.approved_limit_pence:null;
  $("premiumCap").value=((premiumApproved||0)/100).toFixed(2);$("costAck").checked=false;
  $("premiumResult").textContent="Upper bound: "+gbp(q.maximum_reserve_pence)+" · currently authorisable: "+gbp(premiumApproved)+" · "+q.basis;
  enableGenerate();
}catch(e){premiumApproved=null;$("premiumResult").textContent=e.message;enableGenerate()}};

function showMoney(m){
  moneyMonth=m.month;
  $("moneyUsed").textContent=gbp(m.estimated_used_pence)+" / "+gbp(m.allowance_pence);
  $("moneyRemaining").textContent="Estimated remaining: "+gbp(m.remaining_pence)+" · safe budget: "+gbp(m.safe_remaining_pence);
  $("moneyBar").value=m.estimated_used_pence==null?0:Math.min(100,100*m.estimated_used_pence/m.allowance_pence);
  $("moneyBaseline").textContent=m.baseline_recorded?"Manual dashboard sync: "+gbp(m.baseline_pence)+" · "+m.baseline_recorded:"No dashboard balance entered for "+m.month+". Paid requests would be blocked.";
  $("moneyLocal").textContent="Local conservative reserve: "+gbp(m.reserved_pence);
  $("moneyCap").value=(m.cap_pence/100).toFixed(2);$("moneyBuffer").value=(m.buffer_pence/100).toFixed(2);
  $("moneyWarning").textContent=m.estimated_used_pence==null?"Actual account usage unknown.":m.estimated_used_pence>=95000?"95%+ allowance used":m.estimated_used_pence>=90000?"90%+ allowance used":m.estimated_used_pence>=75000?"75%+ allowance used":m.estimated_used_pence>=50000?"50%+ allowance used":"";
}
async function readSettings(){
 try{
  let r=await fetch("/api/settings");if(!r.ok)throw Error("Local settings unavailable");let data=await r.json(),u=data.usage;showMoney(data.money);
  $("budget").value=u.limits.generation;$("daily").value=u.limits.daily;$("monthly").value=u.limits.monthly;
  $("usageTotals").textContent=u.today+" / "+u.limits.daily+" today · "+u.month+" / "+u.limits.monthly+" this month";
  $("usageBar").value=Math.min(100,100*u.today/u.limits.daily);
  $("usageProviders").textContent=Object.entries(u.today_by_provider).map(([k,v])=>k+": "+v).join(" · ")||"No counted attempts today.";
  $("requestEstimate").textContent="Public acquisition: normally 5–6 initial HTTP requests (redirects may add more). "+u.available+" attempts available under your current limits. OS premium cost: £0.00.";
  let c=data.credential;$("keyStatus").textContent=!c.vault_available?"System credential vault unavailable. Install the Studio extra.":c.stored?"Key stored in system credential vault.":"No stored key.";
  $("keySave").disabled=!c.vault_available;$("keyTest").disabled=!c.stored;$("keyRemove").disabled=!c.stored;
 }catch(err){$("saved").textContent=err.message;$("requestEstimate").textContent="Unable to read local request budget."; $("keySave").disabled=true;$("keyTest").disabled=true;$("keyRemove").disabled=true}
}
$("save").onclick=async()=>{try{if(!["budget","daily","monthly"].every(id=>$(id).checkValidity()))throw Error("Enter valid limits.");await post("/api/limits",{generation:Number($("budget").value),daily:Number($("daily").value),monthly:Number($("monthly").value)});$("saved").textContent="Limits saved and enforced by the backend.";await readSettings()}catch(err){$("saved").textContent=err.message}};
$("keyForm").onsubmit=async e=>{e.preventDefault();let key=$("apiKey").value;$("apiKey").value="";$("keySave").disabled=true;try{await post("/api/key/save",{key});$("keyResult").textContent="Key saved to system vault."}catch(err){$("keyResult").textContent=err.message}finally{await readSettings()}};
$("keyTest").onclick=async()=>{$("keyTest").disabled=true;$("keyResult").textContent="Checking OS WFS capabilities…";try{let p=await post("/api/key/test",{});$("keyResult").textContent=p.message}catch(err){$("keyResult").textContent=err.message}finally{await readSettings()}};
$("keyRemove").onclick=async()=>{if(!confirm("Remove the stored OS key from this device?"))return;try{await post("/api/key/remove",{});$("keyResult").textContent="Saved key removed."}catch(err){$("keyResult").textContent=err.message}finally{await readSettings()}};
function pence(id){let el=$(id);if(!el.value.trim()||!el.checkValidity())throw Error("Enter a valid GBP amount.");return Math.round(Number(el.value)*100)}
$("moneySave").onclick=async()=>{try{showMoney(await post("/api/money/settings",{cap:pence("moneyCap"),buffer:pence("moneyBuffer")}));$("moneyResult").textContent="Monetary limits saved."}catch(e){$("moneyResult").textContent=e.message}};
$("moneySync").onclick=async()=>{try{if(!$("moneyConfirm").checked)throw Error("Confirm the account-wide monthly usage.");showMoney(await post("/api/money/sync",{month:moneyMonth,pence:pence("moneyInput"),confirmed:true}));$("moneyConfirm").checked=false;$("moneyInput").value="";$("moneyResult").textContent="Manual balance recorded."}catch(e){$("moneyResult").textContent=e.message}};
$("quote").onclick=async()=>{try{let el=$("quotePages");if(!el.value.trim()||!el.checkValidity())throw Error("Enter 0–360 feature pages.");let q=await post("/api/money/estimate",{mode:"premium_wfs",pages:Number(el.value)});$("quoteResult").textContent="Scenario cost: "+gbp(q.cost_pence)+" · estimated additional charge: "+gbp(q.payable_pence)+" · remaining after: "+gbp(q.after_pence)+" · "+(q.within_money_limits?"Within monetary limits":"Outside limits or account usage unknown")+". "+q.basis}catch(e){$("quoteResult").textContent=e.message}};
readSettings();
window.addEventListener("resize",()=>{drawMap();if(!$("home").hidden)drawTerrain($("heroCanvas"),1);if(realView&&!$("print").hidden)realView.draw(realView.count)});
preset();show("home");refresh();setInterval(refresh,3000);
