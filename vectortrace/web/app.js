"use strict";

const $ = id => document.getElementById(id);
const palette = { teal:"#45d9c4", blue:"#7b9dfb", amber:"#f4b86b", red:"#ff858e", grid:"#29394a", text:"#91a4b8" };
const names = { hard_braking:"Hard braking", hard_acceleration:"Hard acceleration", speed_threshold:"Speed threshold" };
const colors = { hard_braking:palette.red, hard_acceleration:palette.blue, speed_threshold:palette.amber };
const state = { report:null, csv:"", label:"", t:0, playing:false, lastTick:null, frame:null, busy:false };
const fmt = (number, digits=1) => number == null ? "—" : number.toLocaleString("en-US",{maximumFractionDigits:digits});
function timeText(t) {
  const seconds = Math.max(0, Math.floor(t));
  return Math.floor(seconds/60)+":"+String(seconds%60).padStart(2,"0");
}
function status(message="", error=false) {
  $("status").textContent=message;
  $("status").classList.toggle("error",error);
}
function duration() { return state.report.series.at(-1).timestamp_s-state.report.series[0].timestamp_s; }
function startTime() { return state.report.series[0].timestamp_s; }
function currentIndex() {
  const series=state.report.series, target=state.t+startTime();
  let lo=0, hi=series.length;
  while(lo<hi){const mid=(lo+hi)>>1; if(series[mid].timestamp_s<=target) lo=mid+1;else hi=mid;}
  return Math.max(0,lo-1);
}
function inGap(i) {
  const s=state.report.series;
  return i+1<s.length && s[i+1].gap_before && state.t+startTime()>s[i].timestamp_s;
}
function stop() {
  state.playing=false;state.lastTick=null;
  if(state.frame!=null) cancelAnimationFrame(state.frame);
  state.frame=null;$("play").textContent="▶";$("play").setAttribute("aria-label","Play trip");
}
function setTime(t) {
  state.t=Math.max(0,Math.min(duration(),t));
  $("seek").value=state.t;
  $("current-time").textContent=timeText(state.t);
  const index=currentIndex();
  $("current-speed").textContent=inGap(index)?"—":fmt(state.report.series[index].speed_kph,1);
  drawAll();
}
function tick(now) {
  if(!state.playing) return;
  if(state.lastTick==null) state.lastTick=now;
  // Draw at most 10 frames / second; keep actual time-based playback speed.
  if(now-state.lastTick>=100) {
    const next=state.t+(now-state.lastTick)/1000*Number($("rate").value);
    state.lastTick=now;setTime(next);
    if(next>=duration()) {stop();return;}
  }
  state.frame=requestAnimationFrame(tick);
}
function togglePlay() {
  if(!state.report) return;
  if(state.playing){stop();return;}
  if(state.t>=duration()) setTime(0);
  state.playing=true;$("play").textContent="Ⅱ";$("play").setAttribute("aria-label","Pause trip");
  state.frame=requestAnimationFrame(tick);
}
function canvasContext(id) {
  const canvas=$(id), rect=canvas.getBoundingClientRect(), dpr=Math.min(window.devicePixelRatio||1,2);
  const pw=Math.round(rect.width*dpr), ph=Math.round(rect.height*dpr);
  if(canvas.width!==pw||canvas.height!==ph){canvas.width=pw;canvas.height=ph;}
  const ctx=canvas.getContext("2d");ctx.setTransform(dpr,0,0,dpr,0,0);
  ctx.clearRect(0,0,rect.width,rect.height);ctx.font="11px system-ui";
  return {ctx,w:rect.width,h:rect.height};
}
function plot(id,key,accent) {
  const {ctx,w,h}=canvasContext(id);
  if(w<70||h<50) return;
  const s=state.report.series, conf=state.report.config, first=startTime(), span=duration();
  const margin={left:43,right:12,top:8,bottom:23}, width=w-margin.left-margin.right,height=h-margin.top-margin.bottom;
  const accel=key==="acceleration_mps2";
  let min=accel?-conf.braking_mps2:0,max=accel?conf.acceleration_mps2:conf.speed_threshold_kph;
  for(const p of s) if(p[key]!=null){min=Math.min(min,p[key]);max=Math.max(max,p[key]);}
  if(accel){const abs=Math.max(1,Math.ceil(Math.max(Math.abs(min),Math.abs(max))));min=-abs;max=abs;}
  else max=Math.max(20,Math.ceil(max/20)*20);
  const x=t=>margin.left+(t-first)/span*width, y=v=>margin.top+(max-v)/(max-min)*height;
  ctx.save();ctx.beginPath();ctx.rect(margin.left,margin.top,width,height);ctx.clip();
  for(const gap of state.report.gaps){ctx.fillStyle="#7c8fa317";ctx.fillRect(x(gap.start_s),margin.top,x(gap.end_s)-x(gap.start_s),height);}
  for(const e of state.report.events){if(accel&&e.kind==="speed_threshold")continue;ctx.fillStyle=colors[e.kind]+"1c";ctx.fillRect(x(e.start_s),margin.top,Math.max(1,x(e.end_s)-x(e.start_s)),height);}
  ctx.restore();
  const ticks=4;
  for(let i=0;i<=ticks;i++){
    const v=min+(max-min)*i/ticks, yy=y(v);
    ctx.fillStyle=palette.text;ctx.textAlign="right";ctx.textBaseline="middle";ctx.fillText(fmt(v,1),margin.left-8,yy);
    ctx.strokeStyle=palette.grid;ctx.lineWidth=1;ctx.beginPath();ctx.moveTo(margin.left,yy);ctx.lineTo(w-margin.right,yy);ctx.stroke();
  }
  const tickCount=w>520?6:4;
  for(let i=0;i<=tickCount;i++){
    let t=span*i/tickCount,xx=x(t+first);
    ctx.fillStyle=palette.text;ctx.textAlign="center";ctx.textBaseline="top";ctx.fillText(timeText(t),Math.min(w-15,Math.max(15,xx)),h-16);
    ctx.strokeStyle=palette.grid;ctx.beginPath();ctx.moveTo(xx,margin.top);ctx.lineTo(xx,h-margin.bottom);ctx.stroke();
  }
  ctx.save();ctx.beginPath();ctx.rect(margin.left,margin.top,width,height);ctx.clip();
  ctx.strokeStyle=palette.amber;ctx.setLineDash([5,5]);ctx.lineWidth=1;
  for(const threshold of accel?[conf.acceleration_mps2,-conf.braking_mps2]:[conf.speed_threshold_kph]){
    ctx.beginPath();ctx.moveTo(margin.left,y(threshold));ctx.lineTo(w-margin.right,y(threshold));ctx.stroke();
  }
  ctx.setLineDash([]);ctx.strokeStyle=accent;ctx.lineWidth=1.6;ctx.beginPath();
  // Decimate only interior points; keep local extrema and gap boundaries per pixel bucket.
  let previous=null,bucket=null;
  function point(p,breakLine=false){if(breakLine||!previous)ctx.moveTo(x(p.timestamp_s),y(p[key]));else ctx.lineTo(x(p.timestamp_s),y(p[key]));previous=p;}
  function flush(){if(!bucket)return;const points=[bucket.first,bucket.low,bucket.high,bucket.last].sort((a,b)=>a.timestamp_s-b.timestamp_s);for(const p of points)if(p!==previous)point(p);bucket=null;}
  for(const p of s){
    if(p.gap_before||p[key]==null){flush();previous=null;if(p[key]==null)continue;}
    const col=Math.floor(x(p.timestamp_s));
    if(bucket&&bucket.col!==col)flush();
    if(!bucket)bucket={col,first:p,last:p,low:p,high:p};else{bucket.last=p;if(p[key]<bucket.low[key])bucket.low=p;if(p[key]>bucket.high[key])bucket.high=p;}
  }
  flush();ctx.stroke();
  const cursor=x(first+state.t);ctx.strokeStyle="#e8f1f8";ctx.lineWidth=1;ctx.setLineDash([3,3]);ctx.beginPath();ctx.moveTo(cursor,margin.top);ctx.lineTo(cursor,h-margin.bottom);ctx.stroke();ctx.setLineDash([]);
  const idx=currentIndex(), sample=s[idx];
  if(!inGap(idx)&&sample[key]!=null){ctx.fillStyle=accent;ctx.beginPath();ctx.arc(x(sample.timestamp_s),y(sample[key]),3.5,0,Math.PI*2);ctx.fill();}
  ctx.restore();
}
function route() {
  const {ctx,w,h}=canvasContext("route-chart"), s=state.report.series;let minX=Infinity,maxX=-Infinity,minY=Infinity,maxY=-Infinity,count=0;
  for(const p of s) if(p.latitude!=null){count++;minX=Math.min(minX,p.longitude);maxX=Math.max(maxX,p.longitude);minY=Math.min(minY,p.latitude);maxY=Math.max(maxY,p.latitude);}
  $("route-count").textContent=count?count.toLocaleString()+" GPS points":"No GPS points";
  if(count<2){ctx.fillStyle=palette.text;ctx.textAlign="center";ctx.fillText("GPS coordinates unavailable",w/2,h/2);return;}
  const cos=Math.max(.001,Math.cos((minY+maxY)/2*Math.PI/180));
  const scale=Math.min((w-40)/Math.max((maxX-minX)*cos,1e-7),(h-40)/Math.max(maxY-minY,1e-7));
  const x=p=>w/2+(p.longitude-(minX+maxX)/2)*cos*scale,y=p=>h/2-(p.latitude-(minY+maxY)/2)*scale;
  ctx.strokeStyle="#24364a";ctx.lineWidth=1;
  for(let i=16;i<w;i+=24){ctx.beginPath();ctx.moveTo(i,0);ctx.lineTo(i,h);ctx.stroke();}
  for(let i=16;i<h;i+=24){ctx.beginPath();ctx.moveTo(0,i);ctx.lineTo(w,i);ctx.stroke();}
  ctx.strokeStyle=palette.teal;ctx.lineWidth=2.5;ctx.beginPath();let active=false;
  for(const p of s){if(p.latitude==null){active=false;continue;}if(!active||p.gap_before)ctx.moveTo(x(p),y(p));else ctx.lineTo(x(p),y(p));active=true;}ctx.stroke();
  const idx=currentIndex(),p=s[idx];if(p.latitude!=null&&!inGap(idx)){ctx.fillStyle="#45d9c440";ctx.beginPath();ctx.arc(x(p),y(p),11,0,Math.PI*2);ctx.fill();ctx.fillStyle="#fff";ctx.beginPath();ctx.arc(x(p),y(p),4,0,Math.PI*2);ctx.fill();}
  ctx.fillStyle=palette.text;ctx.textAlign="right";ctx.fillText("N ↑",w-11,18);
}
function drawAll(){if(!state.report)return;plot("speed-chart","speed_kph",palette.teal);plot("accel-chart","acceleration_mps2",palette.blue);route();}
function renderEvents() {
  const body=$("event-rows"), kind=$("filter").value;
  body.replaceChildren();
  const events=state.report.events.filter(e=>kind==="all"||e.kind===kind);
  if(!events.length){const tr=body.insertRow();const td=tr.insertCell();td.colSpan=5;td.textContent="No matching events.";return;}
  for(const event of events){
    const tr=body.insertRow(), cell=tr.insertCell(), label=document.createElement("span");
    label.className="event-name "+event.kind;label.textContent=names[event.kind];cell.append(label);
    tr.insertCell().textContent=timeText(event.start_s-startTime());
    tr.insertCell().textContent=fmt(event.duration_s)+" s";
    tr.insertCell().textContent=fmt(event.peak,2)+" "+event.unit;
    const jump=document.createElement("button");jump.type="button";jump.textContent="Jump ↗";
    jump.addEventListener("click",()=>{stop();setTime(event.start_s-startTime());});
    tr.insertCell().append(jump);
  }
}
function load(report,label,csv) {
  stop();state.report=report;state.label=label;state.csv=csv;const s=report.summary;
  $("dashboard").hidden=false;$("export").disabled=false;
  $("source").textContent=label+" · "+s.samples.toLocaleString()+" samples · "+timeText(s.elapsed_s)+" trip";
  $("distance").textContent=fmt(s.distance_km,3)+" km";
  $("average").textContent=s.average_speed_kph==null?"—":fmt(s.average_speed_kph)+" km/h";
  $("maximum").textContent=fmt(s.max_speed_kph)+" km/h";
  $("coverage").textContent=fmt(s.coverage_pct,2)+"%";
  $("gaps").textContent=s.gap_count+" data gap"+(s.gap_count===1?"":"s");
  $("duration").textContent=timeText(s.elapsed_s);
  $("stopped").textContent=timeText(s.stopped_s);
  $("samples").textContent=s.samples.toLocaleString();
  $("event-count").textContent=s.event_count;
  $("seek").max=duration();$("total-time").textContent=timeText(duration());
  for(const el of $("rules").querySelectorAll("input"))el.value=report.config[el.name];
  $("filter").value="all";renderEvents();setTime(0);status();
}
async function request(path,options) {
  const response=await fetch(path,options);
  const data=await response.json();
  if(!response.ok)throw new Error(data.error||"Analysis failed.");
  return data;
}
function seriesCsv(series){
  const keys=["timestamp_s","speed_kph","rpm","latitude","longitude"];
  return keys.join(",")+"\n"+series.map(p=>keys.map(k=>p[k]??"").join(",")).join("\n");
}
async function action(callback){
  if(state.busy)return;
  state.busy=true;stop();status("Analyzing telemetry…");
  $("demo").disabled=true;$("upload").disabled=true;$("rules").querySelector("button").disabled=true;
  try{await callback();}catch(error){status(error.message,true);}
  finally{state.busy=false;$("demo").disabled=false;$("upload").disabled=false;$("rules").querySelector("button").disabled=false;}
}
function analyzeCsv(csv,config,label) {
  return action(async()=>{
    const report=await request("/api/analyze",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({csv,config})});
    load(report,label,csv);
  });
}
function demo(){return action(async()=>{const report=await request("/api/demo");load(report,"Synthetic demo · fictional driving trace",seriesCsv(report.series));});}
$("demo").addEventListener("click",demo);
$("upload").addEventListener("change",async event=>{
  const file=event.target.files[0];event.target.value="";
  if(!file)return;
  if(file.size>9*1024*1024){status("CSV too large. Use a file under 9 MiB.",true);return;}
  try{await analyzeCsv(await file.text(),{},"Imported: "+file.name);}catch(error){status(error.message,true);}
});
$("rules").addEventListener("submit",event=>{event.preventDefault();const config=Object.fromEntries([...new FormData(event.target)].map(([k,v])=>[k,Number(v)]));analyzeCsv(state.csv,config,state.label);});
$("play").addEventListener("click",togglePlay);
$("seek").addEventListener("input",event=>{stop();setTime(Number(event.target.value));});
$("filter").addEventListener("change",renderEvents);
$("export").addEventListener("click",()=>{const blob=new Blob([JSON.stringify({...state.report,source:state.label},null,2)],{type:"application/json"});const url=URL.createObjectURL(blob);const a=document.createElement("a");a.href=url;a.download="vectortrace-report.json";a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);});
new ResizeObserver(()=>drawAll()).observe($("dashboard"));
demo();
