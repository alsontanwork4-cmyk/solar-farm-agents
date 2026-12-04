// Helio dashboard: the UI layer on top of the 3D farm (main.js) and the shared simulation (simulation.js).
import {cases,values} from './simulation.js';
import telemetry from './telemetry.json';
import {nameOf as Wl,bounds} from './geometry.js';
import {mountPlan} from './field-plan.js';
import {panelTurntable} from './turntable.js';
import CSS from './helio.css';

async function ty(){
const boot=window.__boot||{step(){},done(){}};
boot.step(.45,"Building the 3D farm");
/* ---------- data ---------- */
const $=id=>document.getElementById(id);
const esc=t=>String(t).replace(/[&<>"]/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;"})[c]);
const hm=m=>String(Math.floor(m/60)).padStart(2,"0")+":"+String(Math.round(m)%60).padStart(2,"0");
const sum=a=>a.reduce((x,y)=>x+y,0);
const med=a=>{const b=[...a].sort((x,y)=>x-y),m=b.length>>1;return b.length%2?b[m]:(b[m-1]+b[m])/2};
const f1=v=>v.toLocaleString("en-MY",{minimumFractionDigits:1,maximumFractionDigits:1});
const f2=v=>v.toLocaleString("en-MY",{minimumFractionDigits:2,maximumFractionDigits:2});
const f0=v=>Math.round(v).toLocaleString("en-MY");
// Soiling main line (team story, 5 Dec): the telemetry runs to 10:55, so it is extended to 11:15 to allow
// six post-cleaning samples (10:50–11:15) to be verified. Extension rows follow the 10:55 sample (demo data).
const EXT=(()=>{const b=telemetry.soil.find(r=>r.minute===655);let seed=17;const rnd=()=>(seed=seed*16807%2147483647)/2147483647;
  return [660,665,670,675].map((m,k)=>{const poa=b.poa+(k+1)*7,f=poa/b.poa;
    const strings=b.strings.map(a=>a.map(v=>+(v*f*(1+(rnd()-.5)*.012)).toFixed(3)));
    const ac=b.ac.map((v,i)=>+(v*sum(strings[i])/sum(b.strings[i])).toFixed(3));
    return {minute:m,strings,ac,poa,weather:b.weather,synthetic:true}})})();
const SOIL_ROWS=telemetry.soil.concat(EXT).map(r=>({...r,sc:"soil"}));
// "partial" branch: after cleaning, PV08 and PV11 stay at about 79–80% of their healthy peers
const PARTIAL_ROWS=SOIL_ROWS.map(r=>{if(r.minute<645)return r;const strings=r.strings.map(a=>a.slice()),ac=r.ac.slice();
  const peers=strings[8].filter((_,i)=>i<6||i>11).sort((x,y)=>x-y),m9=(peers[5]+peers[6])/2,dc=sum(strings[8]);
  strings[8][7]=m9*.795;strings[8][10]=m9*.79;ac[8]*=sum(strings[8])/dc;return {...r,strings,ac}});
const FAULT_FROM=600;
const FAULT_ROWS=telemetry.soil.map(r=>{
  const strings=r.strings.map(a=>a.slice()),ac=r.ac.slice();
  const peers9=strings[8].filter((_,i)=>i<6||i>11).sort((x,y)=>x-y),m9=(peers9[5]+peers9[6])/2;
  const dc9=sum(strings[8]);for(let i=6;i<12;i++)strings[8][i]=m9;ac[8]*=sum(strings[8])/dc9;
  if(r.minute>=FAULT_FROM){const dc5=sum(strings[4]);strings[4][13]=0;ac[4]*=sum(strings[4])/dc5}
  return {...r,strings,ac,fault:true,sc:"soil"};
});
const rowsFor=cs=>cs==="fault"?FAULT_ROWS:cs==="weather"?telemetry.weather:cs==="partial"?PARTIAL_ROWS:SOIL_ROWS;
const rows=()=>rowsFor(S.cs);
const soilLike=(cs=S.cs)=>cs==="soil"||cs==="partial";
const rec=m=>{const list=rows();let r=list[0];for(const x of list)if(x.minute<=m)r=x;return r};
const sid=r=>r.sc||(r.minute>=660?"weather":"soil");       // which simulation logic applies to a row
const V=(r,sel)=>{const[a,e]=values(sid(r),r,sel);return{act:a,exp:e}};   // team's actual/expected logic (kW)
const inv=(r,i)=>V(r,{type:"inverter",inv:i+1});
const str=(r,i,p)=>V(r,{type:"string",inv:i+1,pv:p+1});
const invs=(r,list)=>list.length===12?V(r,{type:"farm"}):list.length===6&&list[0]%6===0?V(r,{type:"block",block:list[0]/6}):list.reduce((o,i)=>{const v=inv(r,i);o.act+=v.act;o.exp+=v.exp;return o},{act:0,exp:0});
const ALL=[...Array(12).keys()];
const caseKW=r=>V(r,{type:"case"});
// Value for the case area, whatever the scenario
const caseV=r=>soilLike()?caseKW(r):S.cs==="fault"?str(r,4,13):invs(r,ALL);
const TARIFF=.22,PSH=4.5;
// Approval (team story): the Farm Manager may approve alone only if the cost is at most RM300 AND the expected 30-day benefit covers it.
const PER_STRING=50,QUOTE=6*PER_STRING,LIMIT=300,BENEFIT30=384.03,PAYBACK=23.4;   // benefit/payback: team's joint-run estimate

// Backend alert rule (team): below 85% of expected for 6 consecutive five-minute samples (30 min) confirms a fault.
// A confirmed fault opens a case for the agents; an engineer is called only when the agents cannot fix it.
const RULE={ratio:.85,samples:6,every:5};
function caseRatio(cs,r){const v=soilLike(cs)?V(r,{type:"case"}):cs==="fault"?str(r,4,13):V(r,{type:"farm"});return v.exp>0?v.act/v.exp:1}
function lowRun(cs,m){
  // soiling: the backend counts within the day's rule window, which starts at 10:00 (team story: 10:00–10:25 = six samples)
  const list=rowsFor(cs).filter(r=>r.minute<=m&&(!soilLike(cs)||r.minute>=600));
  let n=0;for(let k=list.length-1;k>=0&&caseRatio(cs,list[k])<RULE.ratio;k--)n++;return n;
}
// Longest run in the case window (used to explain why the weather dip never reached the threshold)
function maxRun(cs,m){const list=rowsFor(cs).filter(r=>r.minute<=m);let n=0,best=0;for(const r of list){n=caseRatio(cs,r)<RULE.ratio?n+1:0;best=Math.max(best,n)}return best}
// Recovery rule: every case string at >= 90% of normal for 6 consecutive samples; first full post-cleaning interval ends 10:50.
const RECOVER={ratio:.9,samples:6,from:650},SOIL_AREA=[6,7,8,9,10,11];
const strRatio=(r,p)=>{const v=str(r,8,p);return v.exp>0?v.act/v.exp:1};
function upRun(cs,m){const list=rowsFor(cs).filter(r=>r.minute>=RECOVER.from&&r.minute<=m);let n=0;for(let k=list.length-1;k>=0&&SOIL_AREA.every(p=>strRatio(list[k],p)>=RECOVER.ratio);k--)n++;return n}
function stringsUp(cs,m){const list=rowsFor(cs).filter(r=>r.minute>=RECOVER.from&&r.minute<=m);return SOIL_AREA.map(p=>{let n=0;for(let k=list.length-1;k>=0&&strRatio(list[k],p)>=RECOVER.ratio;k--)n++;return n})}
const AG={
  fm:{name:"Farm Manager",role:"AI agent",short:"FM",c:"#a78bfa",duty:["Orchestrates the other agents","Approves spend up to RM300 when the 30-day benefit covers it; otherwise asks the owner","Informs the owner and sends the daily report","Escalates to an engineer with an investigation report"]},
  pe:{name:"Platform Engineer",role:"AI agent",short:"PE",c:"#38bdf8",duty:["Reads all device data and history","Compares each string with its normal level","Rules out weather, curtailment and storage","Verifies recovery over six samples before a case closes"]},
  ops:{name:"Field Ops Manager",role:"AI agent",short:"FO",c:"#f59e0b",duty:["Sends drone D-02 to inspect","Explains inspection results and proposes the fix","Dispatches cleaning robot R-09","Books an engineer when a case is escalated"]}
};
const who=k=>AG[k].name+" · "+AG[k].role;
const byName={"Platform Engineer":"pe","Farm Manager":"fm","Field Ops Manager":"ops"};
const pct=v=>Math.round(v*100);
const lossOf=(kw,poa)=>{const kWh=kw*(1000/poa)*PSH;return{kWh,rm:kWh*TARIFF}};
const r625=SOIL_ROWS.find(r=>r.minute===625),c625=V(r625,{type:"case"}),lossKW=c625.exp-c625.act;

const SOIL_BASE=[
 {m:625,a:"pe",st:"Investigating",t:"Six strings below normal",x:()=>`INV-09 PV07–PV12 are at ${pct(c625.act/c625.exp)}% of normal, below 85% for ${lowRun("soil",625)} consecutive five-minute samples with enough sunlight. The alert rule (6 samples) is met and the Platform Engineer is woken.`,n:"Rule out weather, curtailment and storage",e:0},
 {m:625,a:"pe",st:"Investigating",t:"Local, not weather",x:`Irradiance is ${r625.poa} W/m² and the other 12 strings on INV-09 are normal. No farm-wide drop and no curtailment: the loss is local to PV07–PV12. It has grown day by day since 2 Dec (96.7% → 91% → 87%). Similar past case: INV-03 soiling, 2–6 Oct.`,n:"Field Ops Manager to inspect PV07–PV12",e:1},
 {m:626,a:"fm",st:"Investigating",t:"Owner informed",x:`For information: INV-09 PV07–12 is about ${f1(lossKW)} kW below normal. The agents are handling it; no action needed.`,n:"Field Ops Manager to send drone D-02",e:1,k:"notify"},
 {m:626,a:"ops",st:"Inspecting",t:"Drone D-02 dispatched",x:"Telemetry alone cannot separate dust from shading or damage. D-02 is flying a six-minute inspection of PV07–PV12.",n:"Analyse the drone images",e:2,d:10000},
 {m:631,a:"ops",st:"Inspecting",t:"Soiling confirmed",x:`The vision model found an even dust film on all six strings (soiling, confidence 0.94). No hotspots, cracks or shading. The Field Ops Manager proposes robot cleaning: 6 strings × RM${PER_STRING} = RM${QUOTE}.`,n:"Farm Manager to weigh cost and benefit",e:3,k:"drone"},
 {m:632,a:"pe",st:"Investigating",t:"Export drop is the battery",x:"Grid export fell by about 250 kW from 10:30. The battery started charging (first full interval in the 10:35 data), so the energy went to storage. This is not a new fault.",n:"Continue with the soiling case",e:3},
 {m:632,a:"fm",st:"Approved",t:"Cleaning approved within authority",x:`RM${QUOTE} is within the Farm Manager's RM${LIMIT} limit, and the expected 30-day benefit (about RM${f0(BENEFIT30)}) covers it: payback about ${PAYBACK} days. Approved without asking the owner. This is an estimate, not guaranteed income.`,n:"Field Ops Manager to dispatch robot R-09",e:3,k:"notify"},
 {m:632,a:"ops",st:"Scheduled",t:"Cleaning robot dispatched",x:"Cleaning order JB-2291 issued to robot R-09 for PV07–PV12: about 13 minutes, no crew needed.",n:"R-09 to clean PV07–PV12",e:3,k:"booking"},
 {m:638,a:"ops",st:"Cleaning",t:"Cleaning in progress",x:"R-09 is cleaning PV07–PV12 on its own. Energy lost before the cleaning finishes is not recovered.",n:"Wait for the cleaning to finish",e:4,d:7500},
 {m:645,a:"ops",st:"Verifying",t:"Cleaning complete",x:"R-09 finished at 10:45. The 10:40–10:45 reading cannot change, so the first full post-cleaning interval ends at 10:50.",n:"Platform Engineer to verify six samples at 90% or more",e:5}
];
const SOIL=SOIL_BASE.concat([
 {m:650,a:"pe",st:"Verifying",t:"Recovery sample 1 of 6",x:"10:50: all six strings are at 90% of normal or more. Six consecutive samples are needed before the case can close.",n:"Keep checking until 11:15",e:5},
 {m:665,a:"pe",st:"Verifying",t:"Recovery sample 4 of 6",x:()=>`${upRun("soil",665)} consecutive samples at 90% or more so far. Two more to go.`,n:"Check the 11:10 and 11:15 samples",e:5},
 {m:675,a:"pe",st:"Resolved",t:"Recovery verified",x:()=>`Six consecutive samples from 10:50 to 11:15 at 90% or more: PV07–PV12 now at ${pct(caseRatio("soil",SOIL_ROWS.find(r=>r.minute===675)))}% of normal. The case may close.`,n:"Farm Manager to close the case",e:7},
 {m:676,a:"fm",st:"Resolved",t:"Case closed",x:`Report sent to Operator Alice: soiling on INV-09 PV07–12 cleaned by robot for RM${QUOTE}, recovery verified 10:50–11:15. Case F-0109 closed with no human input needed.`,n:"No further field work",e:7,k:"notify"}
]);
const PARTIAL=SOIL_BASE.concat([
 {m:650,a:"pe",st:"Verifying",t:"Two strings did not recover",x:()=>{const r=PARTIAL_ROWS.find(r=>r.minute===650);return `10:50: PV07, PV09, PV10 and PV12 are back to about 100%. PV08 is still at ${pct(strRatio(r,7))}% and PV11 at ${pct(strRatio(r,10))}%.`},n:"Keep checking until 11:15",e:5},
 {m:675,a:"pe",st:"Partly recovered",t:"4 of 6 strings verified",x:"Six samples from 10:50 to 11:15: PV07, PV09, PV10 and PV12 passed (90% or more). PV08 and PV11 stayed at about 79–80%: the cleaning did not fix them.",n:"Farm Manager to decide on the open strings",e:5},
 {m:676,a:"fm",st:"Open",t:"Case kept open",x:"Four strings are recorded as recovered. Case F-0109 stays open for PV08 and PV11: a finished cleaning order does not mean the problem is solved. Owner informed.",n:"Field Ops Manager to inspect PV08 and PV11",e:5,k:"notify"},
 {m:677,a:"ops",st:"Investigating",t:"Follow-up inspection",x:"The Field Ops Manager schedules a close-up drone pass on PV08 and PV11 to look for shading, damage or a fault that cleaning cannot remove.",n:"Continue the investigation",e:5}
]);
const WEATHER=cases.weather.map((s,i)=>({m:s.minute,a:byName[s.actor],st:s.status,t:s.title,
  x:i===2?()=>`${s.reason} The farm has been below 85% of the 12:00 reference for ${lowRun("weather",s.minute)} samples; the alert rule needs ${RULE.samples}, so no case for an engineer.`
   :i===4?()=>`${s.reason} The dip lasted ${maxRun("weather",s.minute)} samples below 85%, short of the ${RULE.samples}-sample rule.`:s.reason,
  n:s.next,e:i,k:i===2||i===4?"notify":undefined}));
const f625=FAULT_ROWS.find(r=>r.minute===625),pv14=str(f625,4,13),faultLoss=lossOf(pv14.exp-pv14.act,f625.poa);
const FAULT=[
 {m:625,a:"pe",st:"Investigating",t:"String stopped producing",x:()=>`INV-05 PV14 has produced 0 kW since 10:00. That is below 85% of expected for ${lowRun("fault",625)} samples in a row (30 min), so the alert rule confirms a fault. Its 17 neighbours are at expected output (about ${f2(pv14.exp)} kW each).`,n:"Rule out weather and soiling",e:0},
 {m:625,a:"pe",st:"Investigating",t:"Not weather, not soiling",x:`Irradiance is ${f625.poa} W/m² and the drop is total, not partial. Dust or shade would lower output, not stop it. Likely an electrical fault.`,n:"Field Ops to inspect PV14",e:1},
 {m:626,a:"fm",st:"Investigating",t:"Owner informed",x:`For information: INV-05 PV14 is offline, about ${f1(pv14.exp)} kW lost. The agents are investigating.`,n:"Field Ops to send drone D-02",e:1,k:"notify"},
 {m:626,a:"ops",st:"Inspecting",t:"Drone D-02 dispatched",x:"D-02 is flying a visual and thermal pass over PV14 to look for damage, hotspots or a burnt connector.",n:"Analyse the drone images",e:2,d:10000},
 {m:632,a:"ops",st:"Inspecting",t:"No visible defect",x:"Modules are clean and intact. Thermal: PV14 runs about 9 °C cooler than its neighbours, so no current is flowing. That points to an open circuit (fuse, connector or cable).",n:"Platform Engineer to try a remote reset",e:3,k:"drone"},
 {m:633,a:"pe",st:"Investigating",t:"Remote reset failed",x:"INV-05 re-scanned the string twice. PV14 still reads 0 A. The fault cannot be fixed remotely.",n:"Farm Manager to escalate",e:3},
 {m:634,a:"fm",st:"Escalated",t:"Escalated to engineer",x:"The fault is confirmed by the alert rule, and the agents cannot repair it: it needs an electrical test on site. Investigation report IR-0111 generated and sent to the on-call engineer.",n:"Field Ops to book the engineer",e:3,k:"report"},
 {m:635,a:"ops",st:"Awaiting engineer",t:"Engineer booked",x:`Lim Wei Hong (electrical engineer, on call) is booked for 14:00 today with report IR-0111. Loss while waiting: about ${f1(faultLoss.kWh/PSH*3.4)} kWh.`,n:"Engineer to test PV14 on site",e:3,k:"booking"}
];
const CASES={
  soil:{id:"F-0109",eng:"soil",title:"INV-09 · PV07–12",sub:"6 strings",steps:SOIL,label:"Soiling",before:625,after:675,inv:9,area:SOIL_AREA,date:"5 Dec"},
  partial:{id:"F-0109",eng:"soil",title:"INV-09 · PV07–12",sub:"6 strings",steps:PARTIAL,label:"Soiling · partial",before:625,after:675,inv:9,area:SOIL_AREA,date:"5 Dec"},
  weather:{id:"F-0110",eng:"weather",title:"Block A + Block B",sub:"12 inverters",steps:WEATHER,label:"Cloud cover",before:730,after:755,inv:1,area:[],date:"1 Dec"},
  fault:{id:"F-0111",eng:"fault",title:"INV-05 · PV14",sub:"1 string",steps:FAULT,label:"String fault",before:625,after:null,inv:5,area:[13],date:"5 Dec"}
};
// Closed cases from the dataset history (Sep–Nov), for the agents to compare against
const HISTORY=[["9–10 Sep","INV-05 · PV14","Current fell to zero: burnt connector replaced"],["18 Sep","Whole farm","Grid curtailment to 1,500 kW: recorded only"],["2–6 Oct","INV-03 · 6 strings","Soiling near road works: cleaned"],["15–17 Oct","INV-02 · 2 strings","Low only in the morning: tree shading, trimmed"],["27–29 Oct","INV-11","Overheating (about 80 °C) and derating: vendor replaced the fan"],["8 Nov","INV-03","Readings missing (NULL), meter normal: comms restored, no site visit"],["20–24 Nov","INV-07","Soiling: rain removed only part, then cleaned"]];

/* ---------- state ---------- */
const END0=new URLSearchParams(location.search).get("ending")==="partial"?"partial":"soil";
const S={details:false,demo:true,tab:"overview",cs:END0,soilEnd:END0,i:0,playing:false,sel:{type:"farm"},mInv:9,notes:[],unread:0,chat:[],run:0};
let s,timer=null,base="Whole farm",turntable=null,revealT=null,off=null,offAnim=null;
const C=()=>CASES[S.cs];
const steps=()=>C().steps;
const cur=()=>steps()[S.i];
const now=()=>cur().m;
const R=()=>rec(now());
const done=()=>S.i>=steps().length-1;
const open=()=>cur().st!=="Resolved";
const escalated=()=>S.cs==="fault"&&S.i>=6;
const txt=x=>typeof x==="function"?x():x;

// Where each agent stands for the current step (x, z in farm metres). They stand on the grass strip by the road,
// The Platform Engineer walks to the inverter of the case, the Field Ops Manager walks to the drone pad or to the cleaning robot.
const PLACES={B:{pe:[51,-14],fm:[53,-6.6],ops:[51,1.8]},A:{pe:[-51,-14],fm:[-53,-6.6],ops:[-51,1.8]},mid:{pe:[-1.2,-26],fm:[1.4,-19],ops:[-1.2,-12]}};
const firstSentence=t=>{const p=String(t).split(/(?<=\.)\s/);let s=p[0];if(s.length<40&&p[1])s+=" "+p[1];return s.length>130?s.slice(0,127)+"…":s};
// Plain-language line for each step: shown in the 3D speech bubble and as the headline of the case card,
// so people who are not solar engineers can follow. The technical text (x) stays in the log, the Dashboard and the report.
const PLAIN={
  // soiling
  "Six strings below normal":"Six rows of panels on inverter 9 are making less power than usual. I'm looking into it.",
  "Local, not weather":"It's sunny and the panels next to them are fine, so this isn't the weather.",
  "Owner informed":"Alice, just so you know: we found a problem and we're handling it. Nothing for you to do.",
  "Drone D-02 dispatched":"I'm sending the drone to take a close look at those panels.",
  "Soiling confirmed":"The photos show the panels are covered in dust. A clean should fix it.",
  "Export drop is the battery":"Less power is going to the grid because the battery is charging. That's normal, not a new problem.",
  "Cleaning approved within authority":"Cleaning costs RM300 and earns that back in about 3 weeks. I've approved it.",
  "Cleaning robot dispatched":"The cleaning robot is on its way. It needs about 13 minutes.",
  "Cleaning in progress":"The robot is washing the dusty panels now.",
  "Cleaning complete":"Cleaning is done. Now we check that the power comes back.",
  "Recovery sample 1 of 6":"First check: all six rows are back to normal power.",
  "Recovery sample 4 of 6":"Still good. I check for half an hour to be sure.",
  "Recovery verified":"Power has stayed normal for half an hour. The fix worked.",
  "Case closed":"Problem solved and the case is closed. Alice gets a short report.",
  // soiling, partial ending
  "Two strings did not recover":"Four rows are back to normal, but two are still low after cleaning.",
  "4 of 6 strings verified":"Four rows are fixed. Two still need attention.",
  "Case kept open":"I'm keeping the case open until those two rows are fixed too.",
  "Follow-up inspection":"I'll send the drone back for a closer look at the two rows.",
  // cloud cover
  "Output below reference":"Power dropped across the whole farm at the same time.",
  "Both blocks track irradiance":"A cloud is blocking the sun, so every panel makes less power.",
  "Continue monitoring":"It's just the weather. No need to send anyone. We keep watching.",
  "Verifying recovery":"The sun is back and power is recovering.",
  "Weather-related drop resolved":"The cloud has passed and power is back to normal. Nothing was broken.",
  // string fault
  "String stopped producing":"One row of panels on inverter 5 has stopped making power completely.",
  "Not weather, not soiling":"It's sunny and dust only lowers power, it doesn't stop it. This looks like a broken part.",
  "No visible defect":"The panels look clean and undamaged, but this row is cold: no power is flowing.",
  "Remote reset failed":"We tried restarting it from the control room. It didn't help.",
  "Escalated to engineer":"We can't fix this ourselves. It needs an electrician on site.",
  "Engineer booked":"An electrician is booked for 2 pm with a report of everything we found."
};
const plain=c=>PLAIN[c.t]||firstSentence(txt(c.x));
function crewFor(){
  const c=cur(),prev=steps()[S.i-1],cs=S.cs,inv=C().inv;
  const spots={...(cs==="weather"?PLACES.mid:inv>6?PLACES.B:PLACES.A)};
  if(cs!=="weather"&&!done()){const rz=-36+((inv-1)%6)*8.4;spots.pe=[inv<7?-10.1:10.1,rz+2.8]}
  if(c.e===2)spots.ops=[40.5,20.5];
  else if(c.st==="Cleaning")spots.ops=[49.5,-12];
  const b=bounds({type:"case"},C().eng);
  return {key:cs+":"+S.i+":"+S.run,active:c.a,from:prev&&prev.a!==c.a?prev.a:null,say:plain(c),spots,look:[b.x,b.z]};
}
function engine(){
  const c=cur();
  // Cloud cover darkens the 3D sky in proportion to the irradiance drop against the 12:00 reference (723 W/m²).
  const REF_POA=telemetry.weather.find(r=>r.minute===720).poa;
  const overcast=S.cs==="weather"?Math.max(0,Math.min(1,(REF_POA-R().poa)/(REF_POA*.25))):0;
  s.update({id:C().eng,index:c.e,run:S.run,sel:S.sel,status:c.st,duration:c.d||4800,overcast,dusty:S.cs==="partial"?[8,11]:null,crew:crewFor()});
}
function go(i){
  const list=steps();i=Math.max(0,Math.min(list.length-1,i));
  S.i=i;S.run++;
  const c=list[i];
  if(c.k==="notify"||c.k==="report")notify(c);
  engine();
  // step 1 keeps the whole-farm view; the camera only moves in for the drone, cleaning and verification
  if(S.cs!=="weather"){const blk={type:"block",block:C().inv>6?1:0};if(c.e===2||c.e===4||c.e===3&&list[i-1]&&list[i-1].e===2||c.e===5)s.locate(blk,false)}
  render();
  clearTimeout(timer);
  if(S.playing){if(!done())timer=setTimeout(()=>go(S.i+1),c.d||4800);else{S.playing=false;render()}}
}
function notify(c){
  if(S.notes.some(n=>n.cs===S.cs&&n.t===c.t))return;
  S.notes.unshift({cs:S.cs,m:c.m,t:c.t,x:txt(c.x),k:c.k});S.unread++;
  toast(c.k==="report"?"Escalated: report IR-0111 sent to engineer":AG[c.a].name+": "+c.t,c.k==="report"?"warn":"info");
}
function play(){
  if(S.playing){S.playing=false;clearTimeout(timer);render();return}
  if(done())reset(false);
  S.playing=true;go(S.i+1);
}
function reset(stop=true){
  clearTimeout(timer);if(stop)S.playing=false;S.sel={type:"farm"};S.mInv=S.cs==="weather"?worstInv(rec(C().before)):C().inv;
  S.notes=S.notes.filter(n=>n.cs!==S.cs);S.unread=Math.min(S.unread,S.notes.length);
  s.home();go(0);
}
function setCase(id){if(id===S.cs)return;S.cs=id;S.i=0;reset()}
function select(x){
  S.sel=x;
  if(x.type==="inverter"||x.type==="string")S.mInv=x.inv;
  engine();render();
}

/* ---------- small views ---------- */
const av=(k,sz=30)=>`<span class="av" style="--ac:${AG[k].c};width:${sz}px;height:${sz}px">${AG[k].short}</span>`;
const tone=st=>st==="Resolved"?"ok":st==="Escalated"||st==="Awaiting engineer"?"warn":st==="Verifying"||st==="Observing"||st==="Scheduled"||st==="Approved"?"info":"bad";
function chart(o){
  const W=o.w||520,H=o.h||150,L=40,Rr=o.r2?40:8,T=10,B=22;
  const xs=o.series.flatMap(s=>s.pts.map(p=>p[0])),x0=Math.min(...xs),x1=Math.max(...xs);
  const ys=o.series.filter(s=>!s.right).flatMap(s=>s.pts.map(p=>p[1]));let lo=o.lo??Math.min(...ys),hi=Math.max(...ys);const pd=(hi-lo)*.1||1;lo-=o.lo!=null?0:pd;hi+=pd;
  const X=x=>L+(x-x0)/(x1-x0||1)*(W-L-Rr),Y=(v,a=lo,b=hi)=>T+(1-(v-a)/(b-a))*(H-T-B);
  let r2lo=0,r2hi=1;if(o.r2){const v=o.series.filter(s=>s.right).flatMap(s=>s.pts.map(p=>p[1]));r2lo=0;r2hi=Math.max(...v)*1.1}
  const g=[0,.5,1].map(f=>{const v=lo+pd+(hi-lo-2*pd)*f;return `<line x1="${L}" x2="${W-Rr}" y1="${Y(v)}" y2="${Y(v)}" class="gl"/><text class="ax" x="${L-6}" y="${Y(v)+3}" text-anchor="end">${o.yf?o.yf(v):Math.round(v)}</text>`}).join("");
  const r2=o.r2?[0,.5,1].map(f=>{const v=r2hi/1.1*f;return `<text class="ax" x="${W-Rr+6}" y="${Y(v,r2lo,r2hi)+3}">${Math.round(v)}</text>`}).join(""):"";
  const xt=[[x0,"start"],[(x0+x1)/2,"middle"],[x1,"end"]].map(([x,a])=>`<text class="ax" x="${X(x)}" y="${H-6}" text-anchor="${a}">${o.xf?o.xf(x):x}</text>`).join("");
  const ln=s=>s.pts.length<2?"":`<polyline fill="none" stroke="${s.c}" stroke-width="${s.wd||2}" ${s.dash?'stroke-dasharray="4 3"':""} stroke-linejoin="round" stroke-linecap="round" points="${s.pts.map(p=>X(p[0]).toFixed(1)+","+(s.right?Y(p[1],r2lo,r2hi):Y(p[1])).toFixed(1)).join(" ")}"/>`;
  const cur=o.cursor!=null?`<line x1="${X(o.cursor)}" x2="${X(o.cursor)}" y1="${T}" y2="${H-B}" class="cur"/>`:"";
  return `<svg viewBox="0 0 ${W} ${H}" role="img" aria-label="${esc(o.label||"chart")}">${g}${r2}${o.series.map(ln).join("")}${cur}${xt}</svg>`;
}
const droneURI={};
function droneImg(kind=S.cs){
  if(droneURI[kind])return droneURI[kind];
  if(kind==="fault")return droneURI.fault=thermalImg();
  const c=document.createElement("canvas");c.width=640;c.height=360;const g=c.getContext("2d");
  let seed=3;const rnd=()=>(seed=seed*16807%2147483647)/2147483647;
  g.fillStyle="#4d5a37";g.fillRect(0,0,640,360);
  for(let i=0;i<2500;i++){g.fillStyle=`rgba(${60+rnd()*40},${80+rnd()*40},${40+rnd()*20},.6)`;g.fillRect(rnd()*640,rnd()*360,2,3)}
  const rows=[[40,70],[40,200]];
  for(const[x0,y0]of rows){for(let k=0;k<12;k++){const x=x0+k*47,y=y0;g.fillStyle="#1d2f4a";g.fillRect(x,y,44,96);
    g.strokeStyle="rgba(200,215,235,.35)";g.lineWidth=1;for(let a=1;a<3;a++){g.beginPath();g.moveTo(x+a*44/3,y);g.lineTo(x+a*44/3,y+96);g.stroke()}for(let b=1;b<6;b++){g.beginPath();g.moveTo(x,y+b*16);g.lineTo(x+44,y+b*16);g.stroke()}
    if(k>=3&&k<9){for(let i=0;i<260;i++){g.fillStyle=`rgba(${150+rnd()*40},${120+rnd()*30},${80+rnd()*20},${.15+rnd()*.25})`;g.beginPath();g.arc(x+rnd()*44,y+rnd()*96,1+rnd()*3,0,7);g.fill()}
      const gr=g.createLinearGradient(x,y,x,y+96);gr.addColorStop(0,"rgba(160,128,80,.18)");gr.addColorStop(1,"rgba(160,128,80,.42)");g.fillStyle=gr;g.fillRect(x,y,44,96)}}}
  g.lineWidth=2.5;g.strokeStyle="#f5c542";g.fillStyle="#f5c542";g.font="600 15px system-ui,sans-serif";
  for(const[x0,y0]of rows){g.strokeRect(x0+3*47-5,y0-6,6*47+6,108);const t="soiling 0.94";g.fillRect(x0+3*47-5,y0-28,g.measureText(t).width+12,22);g.fillStyle="#1a1200";g.fillText(t,x0+3*47+1,y0-12);g.fillStyle="#f5c542"}
  g.fillStyle="rgba(0,0,0,.55)";g.fillRect(0,334,640,26);g.fillStyle="#e6eee8";g.font="12px ui-monospace,Menlo,monospace";g.fillText("D-02 · 10:29:14 MYT · INV-09 PV07–PV12 · placeholder frame",10,351);
  return droneURI.soil=c.toDataURL("image/jpeg",.85);
}
// Placeholder thermal frame for the string fault: PV14 runs cool because no current flows.
function thermalImg(){
  const c=document.createElement("canvas");c.width=640;c.height=360;const g=c.getContext("2d");
  let seed=5;const rnd=()=>(seed=seed*16807%2147483647)/2147483647;
  const heat=t=>{const s=[[0,[20,24,80]],[.35,[110,30,140]],[.6,[220,70,40]],[.85,[250,170,40]],[1,[255,240,170]]];let i=1;while(i<s.length-1&&t>s[i][0])i++;const[a,ca]=s[i-1],[b,cb]=s[i],k=(t-a)/(b-a);return `rgb(${ca.map((v,j)=>Math.round(v+(cb[j]-v)*k)).join(",")})`};
  g.fillStyle=heat(.28);g.fillRect(0,0,640,360);
  for(let i=0;i<3000;i++){g.fillStyle=heat(.2+rnd()*.15);g.fillRect(rnd()*640,rnd()*360,3,3)}
  const rows=[[40,70],[40,200]];
  for(const[x0,y0]of rows)for(let k=0;k<12;k++){const x=x0+k*47,cool=k>=8&&k<10;
    for(let yy=0;yy<96;yy+=4)for(let xx=0;xx<44;xx+=4){g.fillStyle=heat(cool?.36+rnd()*.06:.7+rnd()*.12);g.fillRect(x+xx,y0+yy,4,4)}
    g.strokeStyle="rgba(0,0,0,.35)";g.strokeRect(x,y0,44,96)}
  g.lineWidth=2.5;g.strokeStyle="#7cc4ff";g.fillStyle="#7cc4ff";g.font="600 15px system-ui,sans-serif";
  for(const[x0,y0]of rows){g.strokeRect(x0+8*47-5,y0-6,2*47+6,108)}
  const t="PV14 · −9 °C · no current";g.fillRect(40+8*47-5,48,g.measureText(t).width+12,22);g.fillStyle="#04121f";g.fillText(t,40+8*47+1,64);
  g.fillStyle="rgba(0,0,0,.55)";g.fillRect(0,334,640,26);g.fillStyle="#e6eee8";g.font="12px ui-monospace,Menlo,monospace";g.fillText("D-02 · thermal · 10:19:40 MYT · INV-05 PV14 · placeholder frame",10,351);
  return c.toDataURL("image/jpeg",.85);
}
const DETECT={
  soil:[["#f5c542","Soiling","PV07–PV12","0.94"],["#3ccf6e","Hotspot","None","—"],["#3ccf6e","Crack / shading","None","—"]],
  fault:[["#7cc4ff","Cool string (no current)","PV14","0.91"],["#3ccf6e","Visible damage / soiling","None","—"],["#3ccf6e","Hotspot / burnt connector","None visible","—"]]
};
function openDrone(){
  const k=S.cs==="fault"?"fault":"soil";
  $("modal").innerHTML=`<div class="mcard" role="dialog" aria-modal="true" aria-label="Drone inspection"><div class="mh"><div><div class="eb">Drone D-02 · ${k==="fault"?"thermal + visual":"vision model"}</div><h3>${esc(CASES[k].title)}</h3></div><button class="x" data-close aria-label="Close">✕</button></div>
  <img src="${droneImg(k)}" alt="${k==="fault"?"Thermal drone frame: string PV14 is cooler than its neighbours":"Drone frame of six soiled strings, boxed by the vision model"}">
  <table class="det"><thead><tr><th>Detection</th><th>Area</th><th>Confidence</th></tr></thead><tbody>
  ${DETECT[k].map(([d,n,a,p])=>`<tr><td><span class="dot" style="--d:${d}"></span>${n}</td><td>${a}</td><td class="num">${p}</td></tr>`).join("")}</tbody></table>
  <p class="fine">Placeholder frame. In the live build, frames and boxes come from the drone model (Hugging Face) via the backend.</p></div>`;
  $("modal").hidden=false;$("modal").querySelector("[data-close]").focus();
}

/* ---------- investigation report (escalation) ---------- */
// Built from the same telemetry the agents used, so an engineer can start from the evidence.
function reportHTML(){
  const list=FAULT_ROWS.filter(r=>r.minute>=590&&r.minute<=635);
  const ev=list.map(r=>{const v=str(r,4,13);return `<tr><td>${hm(r.minute)}</td><td>${f2(v.act)}</td><td>${f2(v.exp)}</td><td>${r.poa}</td><td>${(n=>n>=RULE.samples?n+" ✓":n+"/"+RULE.samples)(lowRun("fault",r.minute))}</td><td>${r.minute>=FAULT_FROM?"Offline":"Normal"}</td></tr>`}).join("");
  const tl=FAULT.slice(0,7).map(s=>`<li><b>${hm(s.m)} · ${who(s.a)}</b> ${esc(s.t)}. ${esc(txt(s.x))}</li>`).join("");
  return `<article class="report">
  <header><div><div class="eb">Investigation report · for engineer</div><h2>IR-0111 · INV-05 · PV14</h2><p>Case F-0111 · generated by the Helio agents at 10:34 MYT today · Block A, row 5</p></div>
  <dl><div><dt>Priority</dt><dd>High</dd></div><div><dt>Status</dt><dd>Awaiting engineer</dd></div><div><dt>Engineer</dt><dd>Lim Wei Hong · 14:00</dd></div></dl></header>
  <section><h3>Summary</h3><p>String PV14 on inverter INV-05 has produced 0 kW since 10:00 MYT. Its 17 neighbours are at expected output, so the fault is local to this string.
  The agents ruled out weather and soiling and found no visible damage. A remote reset did not restore it. The cause needs an electrical test on site.</p>
  <p><b>Repeat fault:</b> the same string's current fell to zero on 9–10 Sep and a burnt connector was replaced. Check that repair first.</p></section>
  <section><h3>Impact</h3><p>About ${f2(pv14.exp)} kW lost now, roughly ${f0(faultLoss.kWh)} kWh a day (about RM${f0(faultLoss.rm)} at RM${TARIFF.toFixed(2)}/kWh) until repaired.</p></section>
  <section><h3>Evidence · PV14 telemetry</h3><table><thead><tr><th>Time</th><th>PV14 kW</th><th>Expected kW</th><th>Irradiance W/m²</th><th>Below 85% run</th><th>State</th></tr></thead><tbody>${ev}</tbody></table>
  <p class="fine">Expected = median of healthy strings on INV-05 (same method as the platform's actual vs expected). Alert rule: below 85% of expected for 6 consecutive five-minute samples; met at 10:25.</p></section>
  <section><h3>What the agents ruled out</h3><ul>
  <li><b>Weather</b>: irradiance ${f625.poa} W/m² and every other string on INV-05 at expected output.</li>
  <li><b>Soiling or shading</b>: these lower output; they do not stop it. Drone visual pass shows clean, intact modules.</li>
  <li><b>Inverter fault</b>: INV-05's other 17 strings are producing normally.</li>
  <li><b>Transient trip</b>: the string has been at 0 kW for 6+ samples, and two remote re-scans at 10:33 still read 0 A.</li></ul></section>
  <section><h3>Drone findings · D-02</h3><div class="rimg"><img src="${droneImg("fault")}" alt="Thermal frame: PV14 about 9 °C cooler than neighbours"></div>
  <p>Thermal: PV14 modules about 9 °C cooler than neighbours (no current). No hotspot, no visible damage. Placeholder frame in this demo.</p></section>
  <section><h3>Likely causes (agents' ranking)</h3><ol><li>Open MC4 connector, possibly the one replaced on 10 Sep</li><li>Blown string fuse in the INV-05 combiner</li><li>Damaged DC cable between PV14 and the combiner</li></ol></section>
  <section><h3>Suggested checks on site</h3><ol><li>Isolate INV-05 DC input and lock out before any work.</li><li>Check the PV14 string fuse in the combiner.</li><li>Measure PV14 open-circuit voltage at the combiner and compare with a healthy string.</li><li>Inspect and test the MC4 connectors on PV14, starting with the one replaced on 10 Sep.</li><li>Insulation-resistance test on the PV14 cable run.</li><li>After repair, the agents verify recovery automatically over two five-minute samples.</li></ol>
  <p class="fine">Safety: DC strings stay live in daylight. Follow site lock-out/tag-out and wear rated PPE.</p></section>
  <section><h3>Agent timeline</h3><ul class="rtl">${tl}</ul></section>
  <footer>Generated automatically from simulated demo data. Report ID IR-0111.</footer></article>`;
}
function openReport(){
  $("modal").innerHTML=`<div class="mcard wide" role="dialog" aria-modal="true" aria-label="Investigation report IR-0111"><div class="mh noprint"><div><div class="eb">Escalation</div><h3>Investigation report</h3></div>
  <div class="row"><button class="btn" data-act="print">Print / PDF</button><button class="btn" data-act="download">Download</button><button class="x" data-close aria-label="Close">✕</button></div></div>${reportHTML()}</div>`;
  $("modal").hidden=false;$("modal").querySelector("[data-close]").focus();
}
function downloadReport(){
  const doc=`<!doctype html><html lang="en"><head><meta charset="utf-8"><title>IR-0111 · INV-05 · PV14</title><style>body{font:14px/1.5 system-ui,sans-serif;max-width:860px;margin:32px auto;padding:0 20px;color:#111}table{border-collapse:collapse;width:100%}th,td{border-bottom:1px solid #ddd;padding:6px;text-align:left}header{display:flex;justify-content:space-between;gap:20px}dl{margin:0}dt{font-size:12px;color:#666}dd{margin:0 0 6px;font-weight:600}.eb{font-size:12px;text-transform:uppercase;letter-spacing:.06em;color:#3b6d11;font-weight:700}.fine{font-size:12px;color:#666}img{max-width:100%;border-radius:8px}footer{margin-top:24px;font-size:12px;color:#666}</style></head><body>${reportHTML()}</body></html>`;
  const a=document.createElement("a");a.href=URL.createObjectURL(new Blob([doc],{type:"text/html"}));a.download="IR-0111-INV-05-PV14.html";document.body.append(a);a.click();setTimeout(()=>{URL.revokeObjectURL(a.href);a.remove()},500);
  toast("Report downloaded","ok");
}

/* ---------- panels ---------- */
// Figures for the selected area (the case by default), shared by the case card
function zdata(){
  const r=R(),x=S.sel,farm=invs(r,ALL);let v,name,first="Actual";
  if(x.type==="string"){v=str(r,x.inv-1,x.pv-1);name=Wl(x,C().eng)}
  else if(x.type==="inverter"){v=inv(r,x.inv-1);name=Wl(x,C().eng)}
  else if(x.type==="block"){v=invs(r,ALL.slice(x.block*6,x.block*6+6));name="Block "+(x.block?"B":"A")}
  else{v=caseV(r);name=C().title}
  return {v,name,p:v.exp>0?v.act/v.exp:1,farm,pf:farm.exp>0?farm.act/farm.exp:1};
}
function zone(){
  const r=R(),x=S.sel,farm=invs(r,ALL),blk=i=>i<6?"Block A":"Block B";let name,v,sub,first="Actual output";
  if(x.type==="string"){v=str(r,x.inv-1,x.pv-1);name=Wl(x,C().eng);sub=blk(x.inv-1)+" · selected string";first="String output"}
  else if(x.type==="inverter"){v=inv(r,x.inv-1);name=Wl(x,C().eng);sub=blk(x.inv-1)+" · 18 strings";first="Inverter output"}
  else if(x.type==="block"){v=invs(r,ALL.slice(x.block*6,x.block*6+6));name="Block "+(x.block?"B":"A");sub="6 inverters · 108 strings";first="Block output"}
  else{v=caseV(r);name=C().title;first=S.cs==="weather"?"Farm output":"String output";
    sub=S.cs==="weather"?"Both blocks · 12 inverters":S.cs==="fault"?"Block A · 1 string under review":"Block B · 6 strings under review"}
  const p=v.exp>0?v.act/v.exp:1,d=Math.round((p-1)*100),pf=farm.act/farm.exp,tn=q=>q<.85?"t-bad":q<.97?"t-warn":"t-ok";
  return `<div class="zh"><span class="zd" data-t="${p<.97?"warn":"ok"}"></span>Active Zone<span class="tag">${x.type==="farm"?"Active case":"Selected"}</span></div>
  <h3 class="big">${esc(name)}</h3><div class="zsub">${esc(sub)}</div>
  <div class="kv"><span>${first}</span><b class="num ${tn(p)}">${f2(v.act)} kW</b></div>
  <div class="kv"><span>Expected output</span><b class="num">${f2(v.exp)} kW</b></div>
  <div class="kv"><span>Perf. ratio</span><b class="num ${tn(p)}">${pct(p)}%${d?` <em>(${d>0?"+":"−"}${Math.abs(d)}%)</em>`:""}</b></div>
  <div class="kv"><span>Whole farm</span><b class="num ${tn(pf)}">${f2(farm.act)} kW (${pct(pf)}%)</b></div>`;
}
const hl=t=>esc(t).replace(/(\d+(?:\.\d+)?% of (?:normal|expected))/,'<em class="hlw">$1</em>');
function agentCard(){
  const c=cur(),a=AG[c.a],text=esc(plain(c))+(S.details?`<span class="tech">${hl(txt(c.x))}</span>`:"");
  const img=c.k==="drone"?`<button class="mini" data-act="drone" aria-label="Open drone frame"><img src="${droneImg()}" alt=""></button>`:"";
  const rule=ruleLine().replace(/<[^>]+>/g,"");
  let body=`<div class="msg"><div class="mtx">${img}<p>${text}</p></div><div class="aline"><i></i>${esc(rule)} · ${esc(c.n)}</div></div>`;
  if(c.k==="booking")body+=S.cs==="fault"
    ?`<div class="book"><div><small>Engineer</small><b>Lim Wei Hong</b></div><div><small>Visit</small><b class="num">Today 14:00</b></div><div><small>Brief</small><b class="num">IR-0111</b></div></div>`
    :`<div class="book"><div><small>Robot</small><b>R-09</b></div><div><small>Start</small><b class="num">10:40</b></div><div><small>Job</small><b class="num">JB-2291</b></div></div>`;
  const runLbl=S.playing?"Pause":done()?"Replay":S.i===0?"Run investigation":"Resume";
  const z=zdata(),tn=q=>q<.85?"t-bad":q<.97?"t-warn":"t-ok",d=Math.round((z.p-1)*100);
  const stats=`<div class="cstats" aria-label="${esc(z.name)}"><div><small>${esc(z.name)}</small><b class="num ${tn(z.p)}">${f1(z.v.act)} kW</b></div>
  <div><small>Expected</small><b class="num">${f1(z.v.exp)} kW</b></div><div><small>Of expected</small><b class="num ${tn(z.p)}">${pct(z.p)}%${d?` <em>${d>0?"+":"−"}${Math.abs(d)}%</em>`:""}</b></div>
  <div><small>Whole farm</small><b class="num ${tn(z.pf)}">${pct(z.pf)}%</b></div></div>`;
  return `<div class="ahd"><span class="aic" aria-hidden="true">✦</span><div class="att"><b>Helio Agent</b><small><i style="--ac:${a.c}"></i>${who(c.a)} · ${hm(c.m)} MYT</small></div>
  <span class="st" data-t="${tone(c.st)}">${esc(c.st)}</span><button class="chip sm" data-tab="dashboard">History</button></div>
  <div class="abody">${body}</div>${stats}
  <div class="row acts"><button class="btn pri" data-act="play">${runLbl}</button>${escalated()?`<button class="btn hotbtn" data-act="report">Open report IR-0111</button>`:`<button class="btn" data-act="next" ${done()?"disabled":""}>Next step</button>`}<button class="btn" data-act="locate">Locate on map</button><button class="btn dtl" data-act="details" aria-expanded="${S.details}">${S.details?"Hide details":"Details"}</button><button class="lnk" data-act="reset">Reset</button></div>`;
}
// Health of one string: actual vs expected (same values() as every other card).
// Strings inside the open case show "Under review"; a dead string or one below 85% shows red.
const fixWord=()=>S.cs==="weather"?"recovered today":"fixed today";
function strState(r,i,p,snap=false){
  const v=str(r,i,p),q=v.exp>0?v.act/v.exp:1;
  const inCase=S.cs==="weather"||(i===C().inv-1&&C().area.includes(p));
  let k=q<.05?"bad":inCase&&(open()||snap)&&q<.95?"rev":q<.85?"bad":q<.95?"rev":"ok";
  if(!snap&&k==="ok"&&inCase&&cur().st==="Resolved")k="fixed";   // after view: repaired / recovered in this case
  return {q,k};
}
// Inverter with the weakest string right now: what the matrix opens on.
function worstInv(r){let best=0,low=Infinity;for(const i of ALL)for(let p=0;p<18;p++){const{q}=strState(r,i,p);if(q<low){low=q;best=i}}return best+1}
function matrix(compact=true){
  // Once the case has finished, the matrix shows the snapshot at detection ("before maintenance"),
  // the same moment as the left tile of the maintenance log, so the problem stays visible when the cards appear.
  // In demo mode the audience sees this "before" view; turning demo mode off ("Show cards") shows the after view with ticks.
  const snap=done()&&S.demo,r=snap?rec(C().before):R(),i=S.mInv-1,v=r.strings[i];let below=0,fixed=0;
  const cells=v.map((a,p)=>{const{q,k}=strState(r,i,p,snap);if(k==="fixed")fixed++;else if(k!=="ok")below++;const on=S.sel.type==="string"&&S.sel.inv===S.mInv&&S.sel.pv===p+1;
    return `<button class="cell" data-k="${k}" data-pv="${p+1}" aria-pressed="${on}" title="PV${String(p+1).padStart(2,"0")} · ${pct(q)}% of expected${k==="fixed"?" · "+fixWord():""}">${k==="fixed"?"✓ ":""}${String(p+1).padStart(2,"0")}</button>`}).join("");
  return `<div class="hd">String Health Matrix<span class="invsw"><button class="chip sm" data-inv="-1" aria-label="Previous inverter">‹</button><b class="num">INV-${String(S.mInv).padStart(2,"0")}</b><button class="chip sm" data-inv="1" aria-label="Next inverter">›</button></span></div>
  <div class="lg"><i style="--d:#3ccf6e"></i>Normal<i style="--d:#f4b223"></i>Under review<i style="--d:#ef5b4c"></i>Below 85%${fixed?'<span class="li"><i class="fx"></i>'+(S.cs==="weather"?"Recovered today":"Fixed today")+'</span>':""}</div>
  <div class="mx">${cells}</div><div class="fine"><b class="${below?"t-warn":"t-ok"}">${below?below+" of 18 below expected":fixed?fixed+" "+fixWord()+" · all 18 at expected":"All 18 at expected output"}</b> · ${snap?(S.cs==="weather"?"at detection":"before maintenance")+", ":""}${hm(r.minute)} MYT · click string to inspect${snap&&C().after!=null?'<button class="chip sm after" data-demo aria-pressed="true">See after ✓</button>':""}</div>`;
}
function logCard(){
  const c=C(),b=rec(c.before),a=c.after?rec(c.after):null,vb=caseV(b),va=a?caseV(a):null;
  const verified=cur().st==="Resolved",reached=c.after!=null&&now()>=c.after;
  const pendLbl=S.cs==="fault"?(escalated()?"Awaiting engineer":"Investigating"):"Pending";
  const tile=(lbl,r,v,okc,pend)=>`<div class="tl ${pend?"pend":""}"><small>${lbl}</small><b>${pend?pendLbl:C().date+", "+hm(r.minute)}</b><span class="tz">${pend?"Awaiting action":"MYT"}</span><hr>
    <small>Actual power</small><b class="num big2 ${pend?"":okc}">${pend?"—":f2(v.act)+" kW"}</b><small>${S.cs==="weather"?"Expected (12:00 ref.)":"Expected power"}</small><b class="num">${pend?"—":f2(v.exp)+" kW"}</b></div>`;
  const droneDone=S.cs!=="weather"&&S.i>=4;
  return `<div class="lt"><div class="eb">${c.id} · Maintenance log</div><span class="badge" data-t="${tone(cur().st)}">${verified?"Recovery verified":esc(cur().st)}</span></div><h3 class="big lg2">${esc(c.title)}</h3>
  <div class="ba">${tile(S.cs==="weather"?"At detection":"Before maintenance",b,vb,S.cs==="weather"?"t-warn":"t-bad",false)}${tile(S.cs==="weather"?"After recovery":S.cs==="fault"?"After repair":"After maintenance",a,va,"t-ok",!(verified||reached))}</div>
  <div class="row" style="margin-top:10px">${droneDone?`<button class="chip sm" data-act="drone">Drone · ${S.cs==="fault"?"no current on PV14":"soiling 0.94"} ↗</button>`:""}${escalated()?`<button class="chip sm hot" data-act="report">Report IR-0111 ↗</button>`:""}</div>`;
}
// Progress against the backend alert rule, for the case area
function ruleLine(){
  if(soilLike()&&now()>=645){
    const up=stringsUp(S.cs,now()),best=Math.max(0,...up),all=upRun(S.cs,now()),shown=Math.min(RECOVER.samples,S.cs==="partial"?best:all);
    const dots=Array.from({length:RECOVER.samples},(_,k)=>`<i class="${k<shown?"g":""}"></i>`).join("");
    const passed=up.filter(n=>n>=RECOVER.samples).length;
    const msg=now()<RECOVER.from?"Recovery check starts with the 10:50 sample"
      :S.cs==="partial"?`${up.filter(n=>n>0).length} of 6 strings at 90%+ · PV08, PV11 not recovered${passed?` · ${passed} verified`:""}`
      :all>=RECOVER.samples?`Recovery verified · 6 of 6 samples at 90%+`:`Recovery: ${all} of ${RECOVER.samples} samples at 90%+`;
    return `<div class="rule" title="Recovery rule: every string at 90% of normal or more for ${RECOVER.samples} consecutive 5-minute samples"><span class="rd">${dots}</span>${msg}</div>`;
  }
  const n=lowRun(S.cs,now()),met=n>=RULE.samples||(S.cs==="weather"?false:maxRun(S.cs,now())>=RULE.samples);
  const shown=Math.min(n,RULE.samples),dots=Array.from({length:RULE.samples},(_,k)=>`<i class="${k<shown?(met?"r":"y"):""}"></i>`).join("");
  const msg=S.cs==="weather"?(n?`Below 85% for ${n} of ${RULE.samples} samples · not confirmed yet`:`Recovered after ${maxRun("weather",now())} of ${RULE.samples} samples · rule not met`)
    :met?(n?`Below 85% for ${n} samples · fault confirmed`:`Fault was confirmed · output back above 85%`):`Below 85% for ${n} of ${RULE.samples} samples`;
  return `<div class="rule" title="Alert rule: below 85% of expected for ${RULE.samples} consecutive 5-minute samples (30 min)"><span class="rd">${dots}</span>${msg}</div>`;
}
function alertCard(){
  const list=steps(),c=cur(),res=c.st==="Resolved";
  const segs=list.map((_,k)=>`<i class="${k<=S.i?(res?"g":"y"):""}"></i>`).join("");
  return `<div class="hd"><span class="ic">▲</span>${res?"Last alert":"Active alert"}</div>
  <button class="al" data-act="locate"><span class="ai" data-t="${res?"ok":escalated()?"warn":"bad"}">${res?"✓":"!"}</span><span><b>${esc(C().title)}</b><small>${esc(c.st)} · ${C().sub}</small></span><span class="go">↗</span></button>
  <div class="seg">${segs}</div><div class="fine">Step ${S.i+1} of ${list.length} · ${esc(c.n)}</div>${ruleLine()}`;
}
/* ---------- Dashboard: Generation, Panel health, Assets and Agent on one page (layout after the team's Command Centre) ---------- */
const CAP_AC=12*185; // kW, 12 inverters × 185 kW
const dcard=(id,title,right,body,cls="")=>`<section class="dc ${cls}" id="${id}"><div class="dch"><h3>${title}</h3>${right?`<span>${right}</span>`:""}</div>${body}</section>`;
function gauge(v,max){
  const p=Math.max(0,Math.min(1,v/max)),a0=Math.PI*.8,a1=Math.PI*2.2,R0=78,cx=100,cy=96;
  const pt=a=>[cx+R0*Math.cos(a),cy+R0*Math.sin(a)];
  const arc=(t)=>{const a=a0+(a1-a0)*t,[x0,y0]=pt(a0),[x1,y1]=pt(a);return `M${x0.toFixed(1)} ${y0.toFixed(1)}A${R0} ${R0} 0 ${a-a0>Math.PI?1:0} 1 ${x1.toFixed(1)} ${y1.toFixed(1)}`};
  return `<svg class="gauge" viewBox="0 0 200 170" role="img" aria-label="Live AC power ${f0(v)} kW of ${f0(max)} kW"><path d="${arc(1)}" class="gt"/><path d="${arc(p)}" class="gv"/>
  <text x="100" y="96" text-anchor="middle" class="g1">${f0(v)}</text><text x="100" y="118" text-anchor="middle" class="g2">kW · ${pct(p)}% of AC capacity</text>
  <text x="30" y="162" class="g3">0</text><text x="170" y="162" text-anchor="end" class="g3">${f0(max)}</text></svg>`;
}
/* The Dashboard tab is the team's Command Centre dashboard. Served by the gateway (http://…/helio.html) it runs
   on the team's platform backend (dashboard.html). Opened as a file, or with no backend, it runs the same page on
   backend data recorded 5 Dec 13:00–17:00 (teamdash.html, built by vsf-command-centre/scripts/make_offline_dash.mjs). */
let live=null; // null = not checked yet, true = backend reachable, false = recorded data
function checkLive(){
  if(live!==null)return Promise.resolve(live);
  if(!/^https?:$/.test(location.protocol))return Promise.resolve(live=false);
  const t=new Promise(r=>setTimeout(()=>r(null),1500));
  return Promise.race([fetch("/health",{cache:"no-store"}).then(r=>r.ok?r.json():null).catch(()=>null),t]).then(h=>live=!!(h&&h.playback));
}
function showDash(){
  // the dashboard stops refreshing when its "3D farm" button closes it; tell it when it is shown again
  if($("tdash")){try{$("tdash").contentWindow.postMessage({type:"vsf:dashboard-open"},location.origin==="null"?"*":location.origin)}catch(e){}return}
  checkLive().then(on=>{
    if($("tdash"))return;
    const f=document.createElement("iframe");f.id="tdash";f.title="Command Centre dashboard";
    if(on)f.src="dashboard.html";else f.srcdoc=teamDash();
    f.addEventListener("load",()=>{try{const st=f.contentDocument.createElement("style");st.textContent="header{padding-left:52px}";f.contentDocument.head.append(st)}catch(e){}});
    document.body.append(f)});
}
/* Live mode (the gateway answers /health): the Overview tab is the Command Centre's live 3D farm (index.html),
   driven by the platform's events, instead of the scripted story. Opened as a file it keeps the scripted story. */
function mountLive(){
  document.body.classList.add("live");
  const f=document.createElement("iframe");f.id="tfarm";f.title="Live 3D solar farm";f.src="index.html";
  // Helio's Dashboard tab is the dashboard: hide the farm page's own shortcut to it; keep the farm's title clear of Helio's sidebar button
  f.addEventListener("load",()=>{try{const st=f.contentDocument.createElement("style");st.textContent="#dashCard,#dashView{display:none!important}#brand{left:72px!important}";f.contentDocument.head.append(st)}catch(e){}});
  document.body.append(f);
  return {update(){},home(){},zoom(){},locate(){},capture:()=>null,kind:"live"};
}
// recorded dashboard: base64 in <script type="text/plain" id="teamdash"> (added by build.mjs)
function teamDash(){const e=$("teamdash");if(!e)return "<p style='font:14px sans-serif;color:#ccc'>Team dashboard not bundled.</p>";
  const b=atob(e.textContent.trim()),u=new Uint8Array(b.length);for(let i=0;i<b.length;i++)u[i]=b.charCodeAt(i);return new TextDecoder().decode(u)}
window.__helioDashClose=()=>{S.tab="overview";render()};
// the offline team dashboard (iframe) follows this clock; only the soiling case matches its recorded backend data
window.__helioSim=()=>soilLike()?{cs:S.cs,m:cur().m}:null;
addEventListener("message",e=>{if(e.origin===location.origin&&e.data&&e.data.type==="vsf:dashboard-close")window.__helioDashClose()});
function answer(q){
  const f=invs(R(),ALL);
  if(q==="summary")return `At ${hm(now())} the farm makes ${f0(f.act)} kW, ${pct(f.act/f.exp)}% of expected. Case ${C().id} (${C().title}) is ${cur().st.toLowerCase()}.`;
  if(q==="drone"&&S.cs==="fault")return "PV14 stopped completely, which data alone cannot explain. The thermal pass showed the string cold with no visible damage, so the fault is electrical and needs an engineer on site.";
  if(q==="drone")return "The data showed six strings low while their neighbours were fine, but data alone cannot tell dust from shade or a crack. A six-minute drone flight settles it before anyone pays for a site visit.";
  if(q==="cost")return `Cleaning costs RM${QUOTE} (6 strings × RM${PER_STRING}). The expected 30-day benefit is about RM${f0(BENEFIT30)}, so it pays back in about ${PAYBACK} days. That is within my RM${LIMIT} limit and the benefit covers the cost, so I can approve it myself. It is an estimate, not guaranteed income.`;
  return "This dashboard uses scripted replies for the demo. In the live build your message goes to the Farm Manager agent.";
}

/* ---------- render ---------- */
function render(){
  const c=cur();
  $("clock").textContent=C().date+" · "+hm(c.m);
  document.querySelectorAll("#tabs button").forEach(b=>b.setAttribute("aria-current",b.dataset.tab===S.tab?"page":"false"));
  document.querySelectorAll("#scen button[data-cs],#scen2 button[data-cs],#scen3 button[data-cs]").forEach(b=>b.setAttribute("aria-pressed",b.dataset.cs==="soil"?soilLike():b.dataset.cs===S.cs));
  $("bell").dataset.n=S.unread||"";$("bell").setAttribute("aria-label",S.unread?S.unread+" new notifications":"Notifications");
  const ov=S.tab==="overview";
  document.body.dataset.tab=S.tab;document.body.classList.toggle("details",S.details);
  // Demo mode: keep the side cards hidden until the case has run to its end, then reveal them.
  const stage=S.demo&&!done()&&S.tab==="overview",body=document.body;
  if(body.classList.contains("stage")&&!stage&&done()){body.classList.add("reveal");clearTimeout(revealT);revealT=setTimeout(()=>body.classList.remove("reveal"),2600);if(S.tab==="overview")toast("Case complete · full dashboard","ok")}
  body.classList.toggle("stage",stage);
  document.querySelectorAll("[data-demo]").forEach(b=>b.setAttribute("aria-pressed",S.demo));
  if(stage){const a=AG[c.a];
    $("dbar").innerHTML=`<span class="dd" style="--ac:${a.c}"></span><span class="dt"><b>${hm(c.m)} · ${a.name}</b> ${esc(c.t)}</span><span class="dn num">${S.i+1}/${steps().length}</span>`+
      `<button class="btn pri" data-act="play" title="Space">${S.playing?"Pause":S.i===0?"Run demo":"Resume"}</button><button class="btn" data-act="next" title="Right arrow">Next</button>`+
      `<button class="btn ghost" data-demo aria-pressed="true" title="Turn off demo mode and show all cards">Show cards</button>`}
  const HT={overview:["Solar Farm<br>Overview","Real-time generation, panel health and fault investigation · Malaysia Plant A"],dashboard:["Dashboard","Generation, panel health, assets and the agent team on one page."]}[S.tab];
  $("crumb").innerHTML=`<b>Helio</b><span>/</span>${{overview:"Solar farm",dashboard:"Dashboard"}[S.tab]}<span>·</span><em>${esc(SHORT[S.cs]||C().label)}</em>`;
  if($("htitle").dataset.t!==S.tab){$("htitle").innerHTML=HT[0];$("hsub").textContent=HT[1];$("htitle").dataset.t=S.tab}
  if(ov){$("zone").innerHTML=zone();$("agent").innerHTML=agentCard();$("matrix").innerHTML=matrix();$("log").innerHTML=logCard();$("alert").innerHTML=alertCard();}
  else showDash();
  if(!$("notes").hidden)renderNotes();
  layout();
}
function renderNotes(){
  $("notes").innerHTML=`<div class="hd">Notifications<button class="chip sm" data-act="readall">Mark all read</button></div>`+(S.notes.length?S.notes.map(n=>`<div class="nt" data-k="${n.k}"><div class="meta"><time class="num">${hm(n.m)}</time><b>${n.k==="report"?"Escalated to engineer":"Farm Manager · AI agent"}</b></div><b>${esc(n.t)}</b><p>${esc(n.x)}</p>${n.k==="report"&&n.cs===S.cs?'<div class="row"><button class="btn" data-act="report">Open report IR-0111</button></div>':""}</div>`).join(""):'<p class="fine">No notifications yet.</p>');
}
function toast(t,k="info"){const e=document.createElement("div");e.className="toast";e.dataset.t=k;e.textContent=t;$("toasts").append(e);setTimeout(()=>{e.classList.add("out");setTimeout(()=>e.remove(),400)},3600)}

/* ---------- layout + camera offset ---------- */
function layout(){
  if(!s||!s.viewOffset)return;
  const sc=$("scene"),W=sc.clientWidth,H=sc.clientHeight;if(!W||!H)return;
  const mob=innerWidth<900;let ox=0,oy=0;
  if(!mob&&!document.body.classList.contains("stage")){const h=$("hero").getBoundingClientRect(),m=$("markers").getBoundingClientRect();
    $("markers").style.clipPath=`path(evenodd,"M0 0H${m.width}V${m.height}H0Z M0 ${h.top-m.top-8}H${h.right-m.left+16}V${h.bottom-m.top+12}H0Z")`}else $("markers").style.clipPath="";
  const staged=document.body.classList.contains("stage");
  if(!mob){const right=S.tab==="overview"?(staged||!S.details?0:396+16):Math.min(540,innerWidth*.42)+32,bottom=S.tab==="overview"?(staged?$("dbar").offsetHeight+24:$("brow").offsetHeight+16):0;
    const l=0,t=0,r=W-right,b=H-bottom;ox=W/2-(l+r)/2;oy=H/2-(t+b)/2}
  // ease the camera to its new framing instead of jumping
  const want=[ox,oy];if(!off){off=want;s.viewOffset(ox,oy);return}
  cancelAnimationFrame(offAnim);const from=off.slice(),t0=performance.now(),dur=matchMedia("(prefers-reduced-motion: reduce)").matches?1:700;
  const step=now=>{const k=Math.min(1,(now-t0)/dur),e=1-Math.pow(1-k,3);off=[from[0]+(want[0]-from[0])*e,from[1]+(want[1]-from[1])*e];s.viewOffset(off[0],off[1]);if(k<1)offAnim=requestAnimationFrame(step)};
  offAnim=requestAnimationFrame(step);
}

/* ---------- DOM ---------- */
const css=document.createElement("style");css.textContent=CSS;
document.head.append(css);

const SHORT={soil:"Soiling",partial:"Soiling",weather:"Cloud cover",fault:"String fault"};
// Soiling is one scenario with one button. Its partial ending (PV08, PV11 stay dirty) is not on screen:
// open the page with ?ending=partial to run it.
const SCEN=Object.entries(CASES).filter(([k])=>k!=="partial");
const scenBtns=SCEN.map(([k,v])=>`<button type="button" data-cs="${k}">${SHORT[k]||v.label}</button>`).join("");
document.body.insertAdjacentHTML("beforeend",`<div id="vig"></div>
<header id="top"><div class="logo"><svg width="28" height="28" viewBox="0 0 30 30" aria-hidden="true"><circle cx="15" cy="15" r="6" fill="#f5b72a"/><g stroke="#f5b72a" stroke-width="2.4" stroke-linecap="round"><path d="M15 2.5V6M15 24v3.5M2.5 15H6M24 15h3.5M6.2 6.2l2.4 2.4M21.4 21.4l2.4 2.4M6.2 23.8l2.4-2.4M21.4 8.6l2.4-2.4"/></g></svg><span>Helio</span></div>
<button id="sbtog" type="button" aria-label="Collapse sidebar" aria-expanded="true" title="Collapse sidebar"><svg width="18" height="18" viewBox="0 0 24 24" aria-hidden="true" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><rect x="3.5" y="4.5" width="17" height="15" rx="3"/><path d="M9.5 4.5v15M15.5 10l-2 2 2 2"/></svg></button>
<div class="sbsec"><div class="sbl">Main menu</div><div id="tabs" role="navigation" aria-label="Sections"><button type="button" data-tab="overview" title="Overview"><span class="ib"><svg class="ic" width="20" height="20" viewBox="0 0 24 24" aria-hidden="true" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M4 4h7v7H4zM13 4h7v7h-7zM4 13h7v7H4zM13 13h7v7h-7z"/></svg></span><span class="tx">Overview</span><svg class="chev" width="16" height="16" viewBox="0 0 24 24" aria-hidden="true" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="m9 6 6 6-6 6"/></svg></button><button type="button" data-tab="dashboard" title="Dashboard"><span class="ib"><svg class="ic" width="20" height="20" viewBox="0 0 24 24" aria-hidden="true" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M4 19V11M10 19V5M16 19v-6M22 19H2"/></svg></span><span class="tx">Dashboard</span><svg class="chev" width="16" height="16" viewBox="0 0 24 24" aria-hidden="true" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="m9 6 6 6-6 6"/></svg></button></div></div>
<div class="sbsec"><div class="sbl">Scenarios</div><div id="scen3" role="group" aria-label="Scenario">${SCEN.map(([k,v])=>`<button type="button" data-cs="${k}"><svg class="ic" width="18" height="18" viewBox="0 0 24 24" aria-hidden="true" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linejoin="round"><path d="M3.5 7.5a2 2 0 0 1 2-2h4l2 2h7a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2h-13a2 2 0 0 1-2-2z"/></svg><span>${SHORT[k]||v.label}</span></button>`).join("")}</div></div>
<div class="plant" title="Demo Plant A · Malaysia"><i></i><div><b>Demo Plant A · MY</b><small>2.76 MWp · 12 inverters</small></div></div></header>
<section id="hero"><h1 id="htitle">Solar Farm<br>Overview</h1><p id="hsub">Real-time generation, panel health and fault investigation · Malaysia Plant A</p>
<div class="sim"><span id="scen" class="segc" role="group" aria-label="Scenario">${scenBtns}</span></div></section>
<div id="crumb" aria-live="polite"></div>
<div id="topbar"><div class="simpill"><i></i>Sim · <span id="clock" class="num"></span> MYT<button type="button" class="demo-tgl" data-demo aria-pressed="true" title="Demo mode: hide the side cards until the case finishes">Demo<span class="sw" aria-hidden="true"></span></button></div>
<button id="bell" type="button" aria-haspopup="true"><svg width="18" height="18" viewBox="0 0 24 24" aria-hidden="true"><path d="M6 16V11a6 6 0 1 1 12 0v5l1.5 2h-15z M10 20a2 2 0 0 0 4 0" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linejoin="round"/></svg></button>
<span class="uav" title="Operator Alice · Operator">A</span></div>
<div id="dock"><div id="mscen" class="card"><span>Scenario</span><span id="scen2" style="display:flex;gap:4px;flex-wrap:wrap">${SCEN.map(([k,v])=>`<button type="button" class="chip sm" data-cs="${k}">${v.label}</button>`).join("")}<button type="button" class="chip sm" data-demo aria-pressed="true">Demo mode</button></span></div>
<div id="rcol"><section class="card" id="log" aria-label="Maintenance log"></section><section class="card" id="matrix" aria-label="String health matrix"></section><section class="card" id="alert" aria-label="Active alert"></section></div>
<div id="brow"><section class="card" id="zone" aria-label="Active zone"></section><section class="card" id="agent" aria-label="Helio Agent"></section></div>
<section class="card" id="page"></section></div>
<div id="dbar" role="region" aria-label="Demo controls"></div>
<section class="card" id="notes" hidden aria-label="Notifications"></section>
<div id="modal" hidden></div><div id="toasts" aria-live="polite"></div>`);

/* ---------- collapsible sidebar ---------- */
function setSidebar(open){
  // hidden sidebar, like Claude's: a button at the top left slides it in over the farm, and the same button hides it
  document.body.classList.toggle("sbo",open);
  const t=$("sbtog");t.setAttribute("aria-expanded",String(open));t.setAttribute("aria-label",open?"Hide sidebar":"Show sidebar");t.title=t.getAttribute("aria-label");
}
document.body.append($("sbtog"));   // outside the sliding panel, so it stays on screen when the panel is hidden
setSidebar(false);   // every page load opens on the 3D farm with the sidebar hidden

/* ---------- events ---------- */
document.addEventListener("click",e=>{
  const b=e.target.closest("button");
  if(!$("notes").hidden&&!e.target.closest("#notes")&&!e.target.closest("#bell")){$("notes").hidden=true}
  if(e.target.id==="modal"){$("modal").hidden=true;return}
  if(!b)return;
  const d=b.dataset;
  if(d.close!==undefined){$("modal").hidden=true;return}
  if(b.id==="sbtog"){setSidebar(!document.body.classList.contains("sbo"));return}
  if(b.id==="bell"){const h=!$("notes").hidden;$("notes").hidden=h;if(!h){S.unread=0;renderNotes();render()}return}
  if(d.tab){S.tab=d.tab;render();return}
  if(d.demo!==undefined){S.demo=!S.demo;toast(S.demo?"Demo mode on · cards appear when the case finishes":"Demo mode off · all cards shown","info");render();return}
  if(d.cs){setCase(d.cs==="soil"?S.soilEnd:d.cs);return}
  if(d.inv){S.mInv=(S.mInv-1+ +d.inv+12)%12+1;render();return}
  if((d.hi||d.pinv)&&S.tab!=="overview"){S.tab="overview";render()}
  if(d.pv){const x={type:"string",inv:S.mInv,pv:+d.pv};select(x);s.locate(x);return}
  if(d.hi){const x={type:"string",inv:+d.hi,pv:+d.hp};select(x);s.locate(x);return}
  if(d.pinv){const x={type:"inverter",inv:+d.pinv};select(x);s.locate(x);return}
  if(d.q){S.chat.push({me:1,t:b.textContent});S.chat.push({t:answer(d.q)});render();return}
  switch(d.act){
    case"play":play();break;
    case"next":S.playing=false;clearTimeout(timer);go(S.i+1);break;
    case"locate":select({type:"case"});s.locate({type:"case"});break;
    case"reset":reset();break;
    case"details":S.details=!S.details;render();break;
    case"report":$("notes").hidden=true;openReport();break;
    case"print":window.print();break;
    case"download":downloadReport();break;
    case"drone":openDrone();break;
    case"readall":S.unread=0;render();break;
  }
});
document.addEventListener("submit",e=>{if(e.target.id!=="ask")return;e.preventDefault();const q=$("askq").value.trim();if(!q)return;
  const l=q.toLowerCase(),k=/summar|today|status/.test(l)?"summary":/drone/.test(l)?"drone":/cost|worth|price|rm/.test(l)?"cost":"other";
  S.chat.push({me:1,t:q});S.chat.push({t:answer(k)});$("askq").value="";render();$("askq").focus()});
addEventListener("keydown",e=>{
  if(e.key==="Escape"){$("modal").hidden=true;$("notes").hidden=true;setSidebar(false);return}
  if(e.target.closest&&e.target.closest("input,textarea,button,[tabindex]")||S.tab!=="overview"||!$("modal").hidden||live)return;
  if(e.key===" "){e.preventDefault();play()}
  else if(e.key==="ArrowRight"&&!done()){S.playing=false;clearTimeout(timer);go(S.i+1)}
});

/* ---------- mount ---------- */
await new Promise(r=>setTimeout(r,0));   // let the loading screen update before the heavy scene build
if(await checkLive()){s=mountLive();$("fallback").hidden=true}
else try{const{mountTerrain:m}=await import("./main.js");s=m(x=>select(x));$("fallback").hidden=true}
catch(e){console.warn("Using the interactive site plan.",e);$("scene").replaceChildren();base="Farm site plan";s=mountPlan(x=>select(x));s.kind="plan"}
$("plus").onclick=()=>s.zoom(.8);$("minus").onclick=()=>s.zoom(1.25);
$("reset").onclick=()=>{s.home();select({type:"farm"})};
new ResizeObserver(()=>requestAnimationFrame(layout)).observe($("scene"));
addEventListener("resize",()=>requestAnimationFrame(layout));
boot.step(.75,"Reading today's telemetry");
S.run=0;go(0);
// Ready once the first frame with the dashboard has been drawn
boot.step(.9,"Waking the agents");
requestAnimationFrame(()=>requestAnimationFrame(()=>boot.done()));
}
ty();