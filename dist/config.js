// Runtime configuration. Edit this file on the server; no rebuild needed.
window.VSF_CONFIG = {
  // REST base. Same origin behind a reverse proxy is simplest: '/api/v1'.
  // A different host also works, e.g. 'https://api.example.com/api/v1' (the backend must allow CORS).
  apiBase: '/api/v1',
  // SSE stream path, relative to apiBase.
  eventsPath: '/events',
  // Plant id as the platform names it.
  plantId: 'plant-a',
  // Currency label for revenue and loss.
  currency: 'RM',
  // How often to re-sync the simulation clock (ms).
  clockSyncMs: 10000,
  // Safety-net refresh if no tick event arrives (ms of real time). 0 = off.
  fallbackRefreshMs: 60000,
  // Speed buttons on the HUD. `speed` = simulated seconds per real second, as GET /sim/state reports it.
  speedPresets: [{ label: '1×', speed: 60 }, { label: '2×', speed: 120 }, { label: '4×', speed: 240 }],
  // Show the operator panel (branch switch, reset) only with ?op=1 in the URL.
  operatorParam: 'op',
};
