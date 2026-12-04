import {invName,pvName} from './simulation.js';
export const cols = 34, width = 1.02;
export const blockX = n => n < 7 ? -47.2 : 12.5;
export const rowZ = n => -36 + ((n-1)%6)*8.4;
export const stringForCol = col => 1+Math.floor(col*18/cols);
// Strings each single-area scenario is about. The weather case covers the whole farm.
export const caseArea = {soil:{inv:9,first:7,last:12,label:'INV-09 · PV07–12'}, fault:{inv:5,first:14,last:14,label:'INV-05 · PV14'}};
const areaOf = scenario => caseArea[scenario] || caseArea.soil;
export function bounds(sel,scenario){
  if(sel.type==='farm' || (sel.type==='case' && scenario==='weather')) return {x:0,z:-14,w:101,d:49};
  if(sel.type==='block') return {x:blockX(sel.block*6+1)+17.34,z:-15,w:36,d:46};
  const a=areaOf(scenario);
  const n=sel.type==='case'?a.inv:sel.inv;
  const first=sel.type==='case'?a.first:sel.type==='string'?sel.pv:1;
  const last=sel.type==='case'?a.last:sel.type==='string'?sel.pv:18;
  const left=Math.ceil((first-1)*cols/18),right=Math.ceil(last*cols/18);
  return {x:blockX(n)+(left+right)*width/2,z:rowZ(n),w:(right-left)*width,d:3.6};
}
export function nameOf(sel,scenario){
  if(sel.type==='farm') return 'Plant overview';
  if(sel.type==='case') return scenario==='weather'?'Both farm blocks':areaOf(scenario).label;
  if(sel.type==='block') return 'Block '+(sel.block?'B':'A');
  return invName(sel.inv)+(sel.type==='string'?' · '+pvName(sel.pv):'');
}
export function markers(s){
  const list=[];   // block labels removed to keep the farm view calm; only the case and a selected asset get a pin
  if(s.index>=0){const b=bounds({type:'case'},s.id);list.push({sel:{type:'case'},label:(s.status==='Resolved'?'✓ ':s.status==='Verifying'?'◷ ':'! ')+(s.id==='weather'?'Both blocks':areaOf(s.id).label),tone:s.status==='Resolved'?'ok':'warn',pos:[b.x,5,b.z]});}
  if(['inverter','string'].includes(s.sel.type)){const b=bounds(s.sel,s.id);list.push({sel:s.sel,label:nameOf(s.sel,s.id),tone:'selected',pos:[b.x,2.5,b.z+4]});}
  return list;
}
