# Small client for the local test backend: MCP per role + REST. Tokens are read from the backend's credentials file, never printed.
import json, urllib.request, time
BASE='http://127.0.0.1:8002'
C=json.load(open('/home/user/khkam/solar-farm/virtual-solar-farm/backend/var/credentials.json'))
def tok(role):
    t=C.get(role) or C.get('tokens',{}).get(role); return t['token'] if isinstance(t,dict) else t
def rest(method,path,role='human',body=None):
    h={'Authorization':'Bearer '+tok(role),'Content-Type':'application/json'}
    r=urllib.request.Request(BASE+path,json.dumps(body).encode() if body is not None else None,h,method=method)
    try: return json.loads(urllib.request.urlopen(r,timeout=120).read())
    except urllib.error.HTTPError as e: return json.loads(e.read())
class MCP:
    def __init__(s,role):
        s.role=role; s.sid=None; s.n=0
        s._post({"jsonrpc":"2.0","id":0,"method":"initialize","params":{"protocolVersion":"2025-03-26","capabilities":{},"clientInfo":{"name":"offline-recorder","version":"1"}}})
        s._post({"jsonrpc":"2.0","method":"notifications/initialized"})
    def _post(s,body):
        h={'Authorization':'Bearer '+tok(s.role),'Content-Type':'application/json','Accept':'application/json, text/event-stream'}
        if s.sid: h['mcp-session-id']=s.sid
        r=urllib.request.urlopen(urllib.request.Request(f'{BASE}/mcp/{s.role}/',json.dumps(body).encode(),h),timeout=120)
        s.sid=r.headers.get('mcp-session-id') or s.sid; t=r.read().decode()
        if not t.strip(): return None
        if not t.lstrip().startswith('{'): t=[l[6:] for l in t.splitlines() if l.startswith('data: ')][-1]
        return json.loads(t)
    def __call__(s,name,**args):
        s.n+=1; d=s._post({"jsonrpc":"2.0","id":s.n,"method":"tools/call","params":{"name":name,"arguments":args}})
        return d['result'].get('structuredContent') or json.loads(d['result']['content'][0]['text'])
def now(): return json.loads(urllib.request.urlopen(BASE+'/health',timeout=30).read())['playback']['time']
def goto(hhmm):
    """advance the paused clock to 5 Dec hh:mm and wait until the platform has caught up"""
    target=f'2026-12-05T{hhmm}:00+08:00'
    if now()>=target: return
    r=rest('POST','/admin/clock',body={'set_time':target,'paused':True})
    if not r.get('ok'): raise SystemExit(f'clock: {r}')
    for _ in range(600):
        if now()>=target: return
        time.sleep(0.5)
    raise SystemExit('clock did not reach '+target)
