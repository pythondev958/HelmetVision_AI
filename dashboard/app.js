"use strict";
const $ = id => document.getElementById(id);
const H = "Helmet observed", N = "No helmet observed", U = "Uncertain";
let report = null, videoURL = null, hasVideo = false;
const fmt = x => x == null ? "—" : Number(x).toLocaleString("en-US", {maximumFractionDigits:1});
const pct = (n,d) => d ? Math.round(100*n/d) : 0;
const time = s => Math.floor(s/60)+":"+String(Math.floor(s%60)).padStart(2,"0");
const text = (id, value) => {$(id).textContent = value;};
const element = (tag, value, cls) => {const el=document.createElement(tag); if(value!=null)el.textContent=value; if(cls)el.className=cls; return el;};
const showError = message => {text("error",message); $("error").hidden=false;};
const clearError = () => {$("error").hidden=true;};
function validate(r) {
  if (!r || r.schema_version!==1 || !["illustrative_sample","processed_video"].includes(r.mode) || !Array.isArray(r.tracks) || !Number.isFinite(r.summary?.reference_speed_kmh) || r.summary.reference_speed_kmh<=0) throw new Error("Please select a HelmetVision report.json (schema version 1).");
  const ids=new Set();
  for(const x of r.tracks) {
    if (!Number.isInteger(x.track_id)||ids.has(x.track_id)||![H,N,U].includes(x.helmet_status)||!Number.isFinite(x.first_s)||x.first_s<0||!(x.estimated_speed_kmh===null||Number.isFinite(x.estimated_speed_kmh)&&x.estimated_speed_kmh>=0)||![x.helmet_votes,x.no_helmet_votes,x.uncertain_votes].every(v=>Number.isInteger(v)&&v>=0)) throw new Error("Report contains invalid or duplicate track records.");
    ids.add(x.track_id);
  }
  return r;
}
function setReport(r) {
  report=validate(r); clearError();
  const rows=r.tracks, count=rows.length, helmets=rows.filter(x=>x.helmet_status===H).length, bare=rows.filter(x=>x.helmet_status===N).length, unknown=count-helmets-bare;
  const speeds=rows.map(x=>x.estimated_speed_kmh).filter(x=>x!==null), ref=r.summary.reference_speed_kmh;
  const isSample=r.mode==="illustrative_sample", classified=helmets+bare, mean=speeds.length?speeds.reduce((a,b)=>a+b,0)/speeds.length:null;
  text("mode",isSample?"Illustrative sample":"Processed video report");
  text("notice",isSample?"Illustrative sample only — synthetic numbers, not YOLO results. Import your real report after local processing.":("Processed report · "+(r.speed_mode==="assumed_distance"?"Assumed-distance speed demonstration; numbers are illustrative, not measured." : r.speed_mode==="measured_distance"?"Speed estimates based on user-provided calibration; not verified enforcement measurements.":"Speed disabled because road calibration was not supplied.")+(r.partial?" · Partial run.":"")));
  text("sourceName",isSample?"Sample report · attach a matching video if available":r.source_name||"Local traffic video");
  text("total",count);text("rate",classified?fmt(helmets/classified*100)+"%":"—");text("ratedetail",classified+" of "+count+" classified");
  text("mean",mean===null?"—":fmt(mean)+" km/h");text("above",speeds.length?speeds.filter(x=>x>ref).length:"—");
  text("speedDetail",speeds.length+" tracks with estimates");text("reference","Reference: "+fmt(ref)+" km/h");
  text("ringTotal",count);
  const h=pct(helmets,count), n=pct(helmets+bare,count);
  $("ring").style.background=count?"conic-gradient(#83e4aa 0 "+h+"%, #fb947d "+h+"% "+n+"%, #f2ca74 "+n+"% 100%)":"#293a45";
  $("helmetLegend").replaceChildren();
  for(const [label,v,c] of [[H,helmets,"green"],[N,bare,"coral"],[U,unknown,"amber"]]){
    const l=element("div",null,"legend-row"),dot=element("i",null,"statusdot "+c);
    l.append(dot,element("span",label),element("strong",v+" • "+pct(v,count)+"%"));$("helmetLegend").append(l);
  }
  const bins=[[0,20,"0–19"],[20,40,"20–39"],[40,60,"40–59"],[60,80,"60–79"],[80,Infinity,"80+"]];
  const values=bins.map(([low,high])=>speeds.filter(x=>x>=low&&x<high).length);
  const max=Math.max(1,...values);$("histogram").replaceChildren();
  for(let i=0;i<bins.length;i++){
    const col=element("div",null,"hist-col"),bar=element("div",null,"hist-bar");
    bar.style.height=(values[i]/max*115)+"px"; col.append(element("strong",values[i]),bar,element("small",bins[i][2])); $("histogram").append(col);
  }
  text("speedMode",r.speed_mode==="disabled"?"No speed calibration":r.speed_mode==="assumed_distance"||isSample?"Illustrative estimates · km/h":"Calibrated estimates · km/h");
  text("speedNote",speeds.length?"Single estimate per completed two-gate track. Reference is user-selected.":"No speed values are available. Calibrate two road gates first.");
  text("classified",classified+" / "+count);$("classifiedBar").style.width=pct(classified,count)+"%";
  text("speedCoverage",speeds.length+" / "+count);$("speedBar").style.width=pct(speeds.length,count)+"%";
  $("metadata").replaceChildren();
  for(const [k,v] of [["Clip duration",r.duration_s==null?"—":fmt(r.duration_s)+" s"],["Source FPS",fmt(r.source_fps)],["Processed frames",fmt(r.processed_frames)],["Gate distance",r.calibration?fmt(r.calibration.distance_m)+" m"+(r.calibration.assumed?" (assumed)":""):"Not configured"]]){
    $("metadata").append(element("dt",k),element("dd",v));
  }
  renderRows();
}
function renderRows(){
  if(!report)return; const ref=report.summary.reference_speed_kmh,f=$("filter").value;
  let rows=report.tracks.filter(x=>f==="all"||f==="fast"&&x.estimated_speed_kmh!==null&&x.estimated_speed_kmh>ref||x.helmet_status===f);
  rows.sort((a,b)=>$("sort").value==="speed"?(b.estimated_speed_kmh??-1)-(a.estimated_speed_kmh??-1):a.first_s-b.first_s);
  const body=$("trackRows");body.replaceChildren();text("trackCount",rows.length+" of "+report.tracks.length+" tracks shown");
  if(!rows.length){const tr=element("tr"),td=element("td","No tracks match this filter.");td.colSpan=7;tr.append(td);body.append(tr);return;}
  for(const x of rows){
    const tr=element("tr"),cls=x.helmet_status===H?"green":x.helmet_status===N?"coral":"amber",status=element("td");
    status.append(element("span",x.helmet_status,"tag "+cls));
    const compare=x.estimated_speed_kmh===null?"Not estimated":x.estimated_speed_kmh>ref?"Above reference":"At / below";
    const cmp=element("td");cmp.append(element("span",compare,"tag "+(compare==="Above reference"?"amber":"")));
    const review=element("td"),seek=element("button","Seek clip","seek");
    seek.disabled=!hasVideo;seek.addEventListener("click",()=>{const v=$("video");if(!hasVideo)return;v.currentTime=Math.max(0,Math.min(x.speed_at_s??x.first_s,Number.isFinite(v.duration)?v.duration:x.first_s));v.scrollIntoView({behavior:"smooth",block:"center"});});
    review.append(seek);
    tr.append(element("td","#"+x.track_id),element("td",time(x.first_s)),status,element("td",x.helmet_votes+" / "+x.no_helmet_votes+" / "+x.uncertain_votes),element("td",x.estimated_speed_kmh===null?"—":fmt(x.estimated_speed_kmh)+" km/h"),cmp,review);
    body.append(tr);
  }
}
function loadVideo(src){
  const v=$("video");hasVideo=false;v.hidden=true;$("placeholder").hidden=false;
  v.src=src; v.load();
}
$("video").addEventListener("loadedmetadata",()=>{hasVideo=true;$("video").hidden=false;$("placeholder").hidden=true;renderRows();});
$("video").addEventListener("error",()=>{hasVideo=false;$("video").hidden=true;$("placeholder").hidden=false;renderRows(); if(videoURL)showError("This video could not be played. Select the generated H.264 annotated.mp4.");});
$("reportInput").addEventListener("change",async e=>{try{const file=e.target.files[0];if(!file)return;if(file.size>20*1024*1024)throw new Error("Report too large (20 MB limit).");const candidate=validate(JSON.parse(await file.text()));const v=$("video");v.pause();v.removeAttribute("src");v.load();hasVideo=false;v.hidden=true;$("placeholder").hidden=false;if(videoURL)URL.revokeObjectURL(videoURL);videoURL=null;setReport(candidate);}catch(e){showError(e.message);}finally{e.target.value="";}});
$("videoInput").addEventListener("change",e=>{const f=e.target.files[0];if(!f)return;if(videoURL)URL.revokeObjectURL(videoURL);clearError();videoURL=URL.createObjectURL(f);loadVideo(videoURL);e.target.value="";});
$("filter").addEventListener("change",renderRows);$("sort").addEventListener("change",renderRows);
$("csvButton").addEventListener("click",()=>{
  if(!report)return;
  const keys=["track_id","first_s","last_s","helmet_status","helmet_votes","no_helmet_votes","uncertain_votes","estimated_speed_kmh","speed_at_s"];
  const csv=[keys.join(","),...report.tracks.map(r=>keys.map(k=>{let v=r[k]??"";if(typeof v==="string"&&/^[=+\-@]/.test(v))v="'"+v;return '"'+String(v).replaceAll('"','""')+'"';}).join(","))].join("\r\n");
  const a=document.createElement("a"),url=URL.createObjectURL(new Blob([csv],{type:"text/csv"}));a.href=url;a.download=report.mode==="illustrative_sample"?"illustrative_sample_tracks.csv":"helmetvision_tracks.csv";a.click();setTimeout(()=>URL.revokeObjectURL(url),500);
});
function drawSchematic(){
  const canvas=$("schematic"),ctx=canvas.getContext("2d"),W=900,Hh=480;
  ctx.fillStyle="#101f26";ctx.fillRect(0,0,W,Hh);
  ctx.strokeStyle="#1b3038";ctx.lineWidth=1;
  for(let x=0;x<W;x+=28){ctx.beginPath();ctx.moveTo(x,0);ctx.lineTo(x,Hh);ctx.stroke();}
  for(let y=0;y<Hh;y+=28){ctx.beginPath();ctx.moveTo(0,y);ctx.lineTo(W,y);ctx.stroke();}
  function poly(ps,fill,stroke,width=1){ctx.beginPath();ps.forEach(([x,y],i)=>i?ctx.lineTo(x,y):ctx.moveTo(x,y));ctx.closePath();ctx.fillStyle=fill;ctx.fill();if(stroke){ctx.strokeStyle=stroke;ctx.lineWidth=width;ctx.stroke();}}
  poly([[305,60],[590,60],[840,440],[55,440]],"#24343d","#40535b",3);
  poly([[357,111],[542,111],[695,367],[205,367]],"#244a48","#67c7be",2);
  ctx.setLineDash([14,14]);ctx.strokeStyle="#67797c";ctx.lineWidth=3;ctx.beginPath();ctx.moveTo(447,60);ctx.lineTo(447,440);ctx.stroke();ctx.setLineDash([]);
  for(const [a,b,t] of [[[357,111],[542,111],"GATE 1"],[[205,367],[695,367],"GATE 2"]]){
    ctx.strokeStyle="#72dddf";ctx.lineWidth=5;ctx.beginPath();ctx.moveTo(...a);ctx.lineTo(...b);ctx.stroke();ctx.font="bold 16px Segoe UI";ctx.fillStyle="#a5f0ec";ctx.fillText(t,a[0]-88,a[1]+5);
  }
  ctx.setLineDash([5,7]);ctx.strokeStyle="#88e4aa";ctx.lineWidth=2;ctx.beginPath();ctx.moveTo(514,122);ctx.lineTo(610,350);ctx.stroke();ctx.setLineDash([]);
  function bike(x,y,s,color,label){ctx.save();ctx.translate(x,y);ctx.scale(s,s);ctx.fillStyle="#152127";ctx.fillRect(-11,-30,22,61);ctx.fillStyle=color;ctx.fillRect(-7,-22,14,43);ctx.beginPath();ctx.arc(0,-12,9,0,Math.PI*2);ctx.fillStyle="#d9edf3";ctx.fill();ctx.strokeStyle=color;ctx.lineWidth=2;ctx.strokeRect(-28,-39,56,78);ctx.font="bold 13px Segoe UI";ctx.fillStyle=color;ctx.fillText(label,37,0);ctx.restore();}
  bike(550,209,.96,"#83e4aa","HELMET");bike(362,319,1.2,"#f2ca74","UNCERTAIN");
  ctx.fillStyle="#a5b8c3";ctx.font="14px Segoe UI";ctx.fillText("Known road distance",620,254);ctx.fillText("Time between crossings",620,275);
}
drawSchematic();
(async()=>{
  try{
    let r=await fetch("data/report.json",{cache:"no-store"});
    if(r.ok && r.headers.get("content-type")?.includes("json")){
      setReport(await r.json());
      const v=await fetch("data/annotated.mp4",{method:"HEAD"});
      if(v.ok&&v.headers.get("content-type")?.includes("video"))loadVideo("data/annotated.mp4");
    } else throw new Error("sample");
  }catch {
    try{const s=await fetch("data/sample.json");if(!s.ok)throw new Error("sample missing");setReport(await s.json());}
    catch{showError("Start the dashboard with python -m http.server 8000 --directory dashboard, or import report.json.");}
  }
})();
