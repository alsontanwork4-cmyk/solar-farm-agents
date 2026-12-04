// Offline stand-in for the platform: answers the dashboard's fetch / EventSource calls from
// recorded backend responses (scripts/snapshot-data.json, recorded through the gateway).
(function () {
  var D = window.__VSF_SNAP, SN = D.snaps, B = D.bodies;
  var T = SN.map(function (s) { return Date.parse(s.t); });
  var st = { base: T[0], real: performance.now(), paused: true, speed: 60 };
  // inside Helio: follow the 3D farm's scenario clock (window.__helioSim → {m: minutes since midnight on 5 Dec})
  function helio() { try { return parent !== window && parent.__helioSim ? parent.__helioSim() : null; } catch (e) { return null; } }
  function follow() { var h = helio(); if (!h || h.m == null) return false;
    var ms = Date.parse('2026-12-05T00:00:00+08:00') + h.m * 6e4; st.base = Math.max(T[0], Math.min(ms, T[T.length - 1])); st.real = performance.now(); st.paused = true; return true; }
  function now() { follow(); var n = st.paused ? st.base : st.base + (performance.now() - st.real) / 1000 * st.speed;
    if (n >= T[T.length - 1]) { n = T[T.length - 1]; if (!st.paused) { st.base = n; st.paused = true; } } return n; }
  function idx() { var n = now(), i = 0; for (var k = 0; k < T.length; k++) if (T[k] <= n) i = k; return i; }
  function iso(ms) { var d = new Date(ms + 288e5), p = function (x) { return String(x).padStart(2, '0'); };
    return d.getUTCFullYear() + '-' + p(d.getUTCMonth() + 1) + '-' + p(d.getUTCDate()) + 'T' + p(d.getUTCHours()) + ':' + p(d.getUTCMinutes()) + ':' + p(d.getUTCSeconds()) + '+08:00'; }
  function play() { return { time: iso(now()), paused: st.paused, speed: st.speed, data_end: SN[SN.length - 1].t, end_of_data: false }; }
  function json(o, s) { return new Response(typeof o === 'string' ? o : JSON.stringify(o), { status: s || 200, headers: { 'Content-Type': 'application/json' } }); }
  function find(key) {
    var i = idx(), r = SN[i].rec[key];
    for (var d = 1; !r && d < SN.length; d++) r = (SN[i - d] && SN[i - d].rec[key]) || (SN[i + d] && SN[i + d].rec[key]);
    if (!r) { var path = key.split('?')[0]; for (var k in SN[i].rec) if (k.split('?')[0] === path) { r = SN[i].rec[k]; break; } }
    return r;
  }
  window.fetch = function (url, opt) {
    var u = new URL(String(url), location.href.indexOf('about:') === 0 ? 'http://x/' : location.href), m = ((opt && opt.method) || 'GET').toUpperCase();
    var path = u.pathname.replace(/^.*?(\/api\/v1\/|\/health|\/admin\/clock)/, '$1');
    if (path === '/health') return Promise.resolve(json({ ok: true, status: 'ready', playback: play() }));
    if (path === '/admin/clock') {
      var b = {}; try { b = JSON.parse(opt.body || '{}'); } catch (e) {}
      var n = now(); st.base = b.advance_minutes ? Math.min(n + b.advance_minutes * 6e4, T[T.length - 1]) : n; st.real = performance.now();
      if (b.speed) st.speed = Number(b.speed); if (b.paused != null) st.paused = !!b.paused;
      return Promise.resolve(json({ ok: true, summary: 'Operator clock updated.', as_of: iso(now()), data: play() }));
    }
    var r = find(m + ' ' + path + u.search);
    return Promise.resolve(r ? json(B[r[1]], r[0]) : json({ ok: true, data: { items: [] } }));
  };
  // SSE: replay the backend's recorded events up to the current time (as the real stream does on connect),
  // plus one telemetry.tick each time the recorded data moves to the next snapshot
  var EV = D.events || [], ET = EV.map(function (e) { return Date.parse(e.time); });
  function FakeES() { var me = this, last = -1, sent = 0, seq = 1e6, lastT = 0; me.readyState = 1; me.L = {};
    function fire(type, data, id) { var ev = { data: JSON.stringify(data), lastEventId: String(id), type: type }; (me.L[type] || []).forEach(function (f) { f(ev); }); }
    setTimeout(function () { me.onopen && me.onopen({}); }, 50);
    me.timer = setInterval(function () { var n = now();
      if (n < lastT) { location.reload(); return; }   // the 3D case went back in time: start the page again
      lastT = n;
      while (sent < EV.length && ET[sent] <= n) { var e = EV[sent++]; fire(e.type, e, e.seq); }
      var i = idx(); if (i === last) return; var first = last < 0; last = i; if (first) return;
      fire('telemetry.tick', { type: 'telemetry.tick', seq: ++seq, time: SN[i].t, data: {} }, seq); }, 400); }
  FakeES.prototype.addEventListener = function (t, f) { (this.L[t] = this.L[t] || []).push(f); };
  FakeES.prototype.close = function () { this.readyState = 2; clearInterval(this.timer); };
  FakeES.CLOSED = 2; window.EventSource = FakeES;
  // inside Helio: "3D farm" and Escape go back to Helio's overview
  function back(e) { if (parent !== window && parent.__helioDashClose) { e.stopImmediatePropagation(); e.preventDefault(); parent.__helioDashClose(); } }
  addEventListener('click', function (e) { if (e.target.closest && e.target.closest('#closeDash')) back(e); }, true);
  addEventListener('keydown', function (e) { if (e.key === 'Escape') { var d = document; if (!d.querySelector('#agCard.open,#info.open')) back(e); } }, true);
})();
