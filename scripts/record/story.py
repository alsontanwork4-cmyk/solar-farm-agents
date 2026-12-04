# Plays the main soiling story on the test backend with scripted MCP calls (no model), recording the dashboard as it goes.
import json, subprocess, sys
sys.path.insert(0, sys.path[0]); from vsf import MCP, rest, goto, now
D='/tmp/claude-0/-home-user/4b841ac4-13de-568b-9dfa-97b1528385a2/scratchpad/rec/'
T=[f'INV-09.PV{n:02d}' for n in range(7,13)]
snaps=[]
FULL={'09:45','10:00','10:15','10:25','10:30','10:32','10:45','11:00','11:15','11:30'}
def rec(hhmm):
    goto(hhmm); f=f'{D}s_{hhmm.replace(":","")}.json'
    out=subprocess.run(['node',D+'record_one.cjs',f]+(['full'] if hhmm in FULL else []),capture_output=True,text=True).stdout.strip()
    snaps.append({'t':f'2026-12-05T{hhmm}:00+08:00','rec':json.load(open(f))}); print(hhmm,out,flush=True)
def status(role,s,inc=None): rest('POST',f'/api/v1/agents/{role}/status',role,{'status':s,'incident_id':inc})
def ok(r,what):
    if not r.get('ok'): raise SystemExit(f'{what}: {json.dumps(r)[:600]}')
    return r['data']
def times(a,b,extra=()):
    m=a; out=set(extra)
    while m<=b: out.add(m); m+=5
    return [f'{x//60:02d}:{x%60:02d}' for x in sorted(out)]
pe,ops,mgr=MCP('pe'),MCP('ops'),MCP('mgr')
inc=None; drone=None; clean=None; apr=None; resolved=False
for hhmm in times(585,690,extra=(626,631,632,638)):
    goto(hhmm); m=int(hhmm[:2])*60+int(hhmm[3:])
    if inc is None:
        items=ok(rest('GET','/api/v1/incidents?status=open'),'incidents')['items']
        if items:
            inc=items[0]['incident_id']; print('platform opened',inc,items[0].get('title'))
            status('pe','thinking',inc)
            ok(pe('get_incident',incident_id=inc),'get_incident')
            ok(pe('log_step',incident_id=inc,kind='observation',text='INV-09 PV07–PV12 below 85% of baseline for six comparable intervals since 10:00; irradiance normal, other strings on INV-09 normal.'),'log')
            ok(pe('update_incident',incident_id=inc,status='awaiting_field',assignee='pe',hypotheses=[{'cause':'soiling','confidence':0.6},{'cause':'shading','confidence':0.25},{'cause':'module damage','confidence':0.15}]),'update')
            ok(pe('handoff',incident_id=inc,to='ops',type='inspection_request',summary='Please inspect INV-09 PV07–PV12: local drop, weather ruled out.',payload={'targets':T},idempotency_key='rec-pe-handoff-1'),'handoff')
            status('pe','waiting',inc)
    if inc and drone is None and m>=626:
        status('ops','walking',inc)
        drone=ok(ops('create_task',type='drone_inspection',targets=T,asset_id='D-02',incident_id=inc,reason='PE inspection request: six strings on INV-09 below baseline; separate dust, shade and damage.',priority='high',idempotency_key='rec-ops-drone-1'),'drone')['task_id']
        print('drone',drone); status('ops','waiting',inc)
    if drone and clean is None and m>=631:
        t=ok(ops('get_task',task_id=drone),'get_task')
        print('drone task',t['status'],json.dumps(t.get('result'))[:200])
        if t['status']=='completed':
            status('ops','thinking',inc)
            ok(ops('log_step',incident_id=inc,kind='observation',text=f'Drone inspection {drone}: even dust film on all six strings, no cracks or hotspots.'),'log2')
            d=ok(ops('create_task',type='robot_cleaning',targets=T,asset_id='R-09',incident_id=inc,reason=f'Inspection {drone} found soiling on all six strings; robot cleaning restores output.',priority='high',idempotency_key='rec-ops-clean-1'),'clean')
            clean,apr=d['task_id'],d.get('approval_id'); print('cleaning',clean,apr,d.get('status'))
            ok(ops('handoff',incident_id=inc,to='mgr',type='cleaning_proposal',summary='Cleaning by R-09 proposed for INV-09 PV07–PV12.',payload={'targets':T,'task_ids':[drone,clean]},idempotency_key='rec-ops-handoff-1'),'handoff2')
            if apr:
                status('mgr','thinking',inc)
                a=ok(mgr('decide_approval',approval_id=apr,decision='approve',comment='Within RM300 and the 30-day benefit covers the cost.'),'approve')
                print('approval',a.get('status'),a.get('decision')); status('mgr','idle',inc)
            status('ops','waiting',inc)
    if clean and m>=650 and not resolved:
        t=ok(ops('get_task',task_id=clean),'get_task2')
        if t['status']=='completed' and m<670: status('pe','thinking',inc)
        if m>=675:
            an=ok(pe('list_anomalies',plant_id='plant-a',status=None),'anoms')['items']
            print('anomalies',json.dumps([{k:a.get(k) for k in ('anomaly_id','status','recovered_targets','remaining_targets')} for a in an])[:400])
            if all(a.get('status')!='open' for a in an):
                ok(pe('log_step',incident_id=inc,kind='result',text='All six strings at 90% of baseline or more for six comparable intervals (10:50–11:15); anomaly closed.'),'log3')
                ok(pe('update_incident',incident_id=inc,status='resolved',root_cause={'cause':'Soiling on INV-09 PV07–PV12, removed by robot cleaning; six recovery intervals at 90% or more.','evidence':[drone,clean]}),'resolve')
                resolved=True; print('resolved'); status('pe','idle',inc); status('ops','idle',inc)
    rec(hhmm)
json.dump(snaps,open(D+'snapshot-data.json','w'))
print('done',len(snaps),'snapshots, resolved',resolved)
