// Presentation only: no invented progress, time estimates or completion events.
export function areaFeedback(width,height,engine='phase55') {
  if(!Number.isFinite(width)||!Number.isFinite(height)||width<1||height<1)return {valid:false,tone:'warning',message:'Drag a larger area — at least 1 metre on each side.'};
  const area=width*height,limit=engine==='phase55'?3950000:250000;
  if(area>limit)return {valid:false,tone:'error',message:engine==='phase55'?'Above the single-region generation limit (3.95 km²). Plan a tiled large world; unified generation is not yet enabled.':'Area too large. Keep this legacy build below 0.25 km² to allow for chunk alignment.'};
  return {valid:true,tone:area>=100000?'warning':'ready',message:area>=100000?'Large build — allow more time, storage and API requests.':'Area ready. Name your world, then choose Build world.'};
}
export function buildFeedback(event) {
  if(event.type==='error')return {title:'Build needs attention',detail:event.message||event.stage||'The engine stopped. Review the build details before trying again.',tone:'error'};
  if(event.type==='cancelled')return {title:'Build cancelled',detail:event.stage||'The build has stopped.',tone:'idle'};
  if(event.type==='paused')return {title:'Build paused',detail:'The engine has reached a safe stopping point. Choose Resume to continue.',tone:'paused'};
  if(event.type==='resumed')return {title:'Build resumed',detail:event.stage||'The engine is continuing your build.',tone:'working'};
  if(event.type==='complete')return {title:event.native_export?'World checked and saved':'Block data saved',detail:event.stage||'Build complete.',tone:'complete'};
  if(event.type==='download')return {title:'Gathering terrain data',detail:`Downloaded ${(event.downloaded_bytes/1e6).toFixed(1)} of ${(event.total_bytes/1e6).toFixed(1)} MB.`,tone:'working'};
  const raw=event.stage||'';
  if(!raw)return null;
  const title=/validat|readback|read.back|verif/i.test(raw)?'Checking your world':/export|writ|compos|archive|packag/i.test(raw)?'Saving your world':/acquir|download|fetch|source geometry/i.test(raw)?'Gathering world data':/terrain|elevation|DTM|DSM/i.test(raw)?'Shaping the terrain':/reconstruct|voxel|block|material|lidar/i.test(raw)?'Building your world':'Preparing your world';
  return {title,detail:raw,tone:'working'};
}
