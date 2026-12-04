import telemetry from './telemetry.json';

export const roles = ['Platform Engineer', 'Field Ops Manager', 'Farm Manager'];
const step = (minute, actor, status, title, reason, next) => ({ minute, actor: roles[actor], status, title, reason, next });
export const cases = {
  soil: [
    step(625, 0, 'Investigating', 'Output below reference', 'Six strings on INV-09 are below their healthy neighbours. Cause under investigation.', 'Compare weather and peer strings'),
    step(625, 0, 'Investigating', 'The drop is local', 'Other strings on the same inverter track the available sunlight. Telemetry alone cannot separate dust from shade.', 'Field Ops Manager to inspect PV07–PV12'),
    step(625, 1, 'Inspecting', 'D-02 dispatched', 'A simulated inspection can distinguish the remaining causes. Cause under investigation.', 'Await the six-minute inspection report'),
    step(631, 1, 'Investigating', 'Inspection confirms soiling', 'D-02 reports an even dust film on the six strings, with no hot spots or cracks.', 'Farm Manager to review the cleaning quote'),
    step(632, 2, 'Cleaning', 'Robot cleaning authorised', 'The inspection supports cleaning. The RM300 simulated quote meets the RM300 demo authorisation limit. One order issued to R-09.', 'Field Ops Manager to complete the cleaning'),
    step(645, 1, 'Verifying', 'Verifying recovery', 'R-09 completed the order. The case stays open until two new five-minute readings pass.', 'Platform Engineer to verify all six strings'),
    step(650, 0, 'Verifying', 'First recovery sample passed', 'Each affected string is within 5% of the healthy peer median. One more sample is required.', 'Check the 10:55 MYT sample'),
    step(655, 2, 'Resolved', 'Recovery verified', 'Platform Engineer verified all six strings at 10:50 and 10:55 MYT. Farm Manager closed the incident.', 'No further field work')
  ],
  weather: [
    step(730, 0, 'Investigating', 'Output below reference', 'Block A and Block B lost power in the same interval. Cause under investigation.', 'Compare EMI-01 with both blocks'),
    step(730, 0, 'Investigating', 'Both blocks track irradiance', 'Irradiance fell from 723 to 516 W/m² while the two blocks each fell from about 890 to 640 kW.', 'Farm Manager to review the weather evidence'),
    step(735, 2, 'Observing', 'Continue monitoring', 'The decline is shared across the farm and matches the irradiance drop. A field visit would add no diagnostic evidence.', 'Platform Engineer to watch for clearing skies'),
    step(750, 0, 'Verifying', 'Verifying recovery', 'Both blocks and irradiance are back within 5% of their 12:00 readings. A second sample is due.', 'Check the 12:35 MYT sample'),
    step(755, 2, 'Resolved', 'Weather-related drop resolved', 'Both blocks and irradiance recovered at 12:30 and 12:35 MYT. No inspection or cleaning was needed.', 'No further field work')
  ]
};
export const fmtTime = m => String(Math.floor(m / 60)).padStart(2, '0') + ':' + String(m % 60).padStart(2, '0');
export const invName = n => 'INV-' + String(n).padStart(2, '0');
export const pvName = n => 'PV' + String(n).padStart(2, '0');
export const readyMinute = id => id === 'soil' ? 620 : 720;
export const samples = (id, minute) => telemetry[id].filter(row => row.minute <= minute);
const ref = telemetry.weather.find(row => row.minute === 720);
const sum = values => values.reduce((a,b) => a + b, 0);
function healthyMedian(row, n) {
  const peers = row.strings[n].filter((_,i) => n !== 8 || i < 6 || i > 11).slice().sort((a,b) => a-b);
  return (peers[(peers.length-1)>>1] + peers[peers.length>>1]) / 2;
}
export function values(id, row, sel) {
  if (sel.type === 'string') {
    const n = sel.inv - 1, j = sel.pv - 1;
    return [row.strings[n][j], id === 'weather' ? ref.strings[n][j] : healthyMedian(row,n)];
  }
  if (sel.type === 'case' && id === 'soil') return [sum(row.strings[8].slice(6,12)), healthyMedian(row,8)*6];
  const start = sel.type === 'inverter' ? sel.inv-1 : sel.type === 'block' ? sel.block*6 : 0;
  const end = sel.type === 'inverter' ? start+1 : sel.type === 'block' ? start+6 : 12;
  let expected = 0;
  for (let n=start;n<end;n++) {
    const dc = sum(row.strings[n]);
    expected += id === 'weather' ? ref.ac[n] : row.ac[n] * healthyMedian(row,n) * 18 / dc;
  }
  return [sum(row.ac.slice(start,end)),expected];
}
export function affected(id, sel) {
  if (sel.type === 'case') return true;
  if (sel.type === 'farm') return false;
  if (id === 'weather') return true;
  if (sel.type === 'block') return sel.block === 1;
  return sel.inv === 9 && (sel.type !== 'string' || (sel.pv >=7 && sel.pv <=12));
}
export function passes(id, row) {
  const inRange = ratio => ratio >= .95 && ratio <= 1.05;
  if (id === 'weather') return [0,1].every(block => {
    const [actual,expected] = values(id,row,{type:'block',block});
    return inRange(actual / expected);
  }) && inRange(row.poa / ref.poa);
  return row.strings[8].slice(6,12).every(kw => inRange(kw / healthyMedian(row,8)));
}
export function verified(id, minute, count) {
  const last = samples(id,minute).slice(-count);
  const earliest = id === 'soil' ? 650 : 750;
  return last.length === count && last.every((row,i) => row.minute >= earliest && (!i || row.minute-last[i-1].minute===5) && passes(id,row));
}
