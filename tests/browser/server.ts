import { spawn } from 'node:child_process';
import { once } from 'node:events';
import { readFile } from 'node:fs/promises';
import { createServer } from 'node:net';
import { createInterface } from 'node:readline';
import { test as base } from '@playwright/test';

export { expect } from '@playwright/test';
export type { APIRequestContext, APIResponse, Locator, Page, Request } from '@playwright/test';

/** Scenario switches read by tests/serve_browser.py, for example `{ SOLAR_E2E_PLATFORM: '1' }`. */
export type ServerEnv = Record<string, string>;

export const PLATFORM: ServerEnv = { SOLAR_E2E_PLATFORM: '1' };
export const MANAGER: ServerEnv = { ...PLATFORM, SOLAR_E2E_MANAGER: '1' };
/** Run the app on the pinned Solar-Farm platform (fixture bundle, clock paused at 09:45 MYT, no model). */
export const VSF: ServerEnv = { SOLAR_E2E_VSF: '1' };

const READY_MS = 30_000;
const STOP_MS = 5_000;

async function freePort() {
  const listener = createServer().listen(0, '127.0.0.1');
  await once(listener, 'listening');
  const address = listener.address();
  await new Promise<void>((resolve) => listener.close(() => resolve()));
  if (typeof address !== 'object' || !address) throw new Error('Could not allocate a browser test port.');
  return address.port;
}

function stopper(child: ReturnType<typeof spawn>) {
  const exited = once(child, 'exit');
  return async () => {
    if (child.exitCode !== null || child.signalCode !== null) return;
    child.kill('SIGTERM');
    const timer = setTimeout(() => child.kill('SIGKILL'), STOP_MS);
    await exited;
    clearTimeout(timer);
  };
}

/** The platform's operator clock body, as POST /admin/clock takes it. */
export type VsfClock = { advance_minutes?: number; speed?: number; paused?: boolean };

/** A pinned platform owned by one test. Its tokens stay in Node: the browser reaches it only through /api/vsf/*. */
export type VsfPlatform = {
  url: string;
  credentialsFile: string;
  /** Move the platform clock directly, as the platform's human role. */
  clock: (body: VsfClock) => Promise<{ time: string; paused: boolean; speed: number }>;
  /** Stop the platform process, for example to test the offline state. */
  stop: () => Promise<void>;
  /** Stage an outage: stop the platform but keep its data, so up() can restart it. */
  down: () => Promise<void>;
  /** Restart the platform after down(), on the same address and data, once it reports ready. */
  up: () => Promise<void>;
};

/** Each line a child prints, in order, without losing lines that arrive before anyone waits. */
function lineReader(child: ReturnType<typeof spawn>) {
  const buffered: string[] = [];
  const waiting: ((line: string | undefined) => void)[] = [];
  createInterface({ input: child.stdout! }).on('line', (line) => {
    const next = waiting.shift();
    if (next) next(line);
    else buffered.push(line);
  });
  child.once('exit', () => { for (const next of waiting.splice(0)) next(undefined); });
  return (timeout: number) => {
    if (buffered.length) return Promise.resolve(buffered.shift());
    if (child.exitCode !== null || child.signalCode !== null) return Promise.resolve(undefined);
    return new Promise<string | undefined>((resolve) => {
      const timer = setTimeout(() => {
        waiting.splice(waiting.indexOf(settle), 1);
        resolve(undefined);
      }, timeout);
      const settle = (line: string | undefined) => {
        clearTimeout(timer);
        resolve(line);
      };
      waiting.push(settle);
    });
  };
}

/** Start the pinned platform (tests/serve_vsf_platform.py) with the fixture bundle. */
export async function startVsfPlatform(): Promise<VsfPlatform> {
  const child = spawn('uv', ['run', '--locked', 'python', '-m', 'tests.serve_vsf_platform'], {
    stdio: ['pipe', 'pipe', 'inherit'],
    env: Object.fromEntries(Object.entries(process.env).filter(([key]) => !key.startsWith('VSF_'))),
  });
  const stop = stopper(child);
  const nextLine = lineReader(child);
  const first = await nextLine(READY_MS);
  if (!first) {
    await stop();
    throw new Error('The platform did not start: run `npm run vsf:setup` and check its log above.');
  }
  const { url, credentials_file: credentialsFile } = JSON.parse(first) as { url: string; credentials_file: string };
  const { human } = JSON.parse(await readFile(credentialsFile, 'utf8')) as { human: string };
  /** Send an outage command to tests/serve_vsf_platform.py and wait for its acknowledgement. */
  const command = async (state: 'down' | 'up') => {
    child.stdin!.write(`${state}\n`);
    const reply = await nextLine(READY_MS);
    if (!reply || (JSON.parse(reply) as { state?: string }).state !== state) {
      throw new Error(`The platform did not acknowledge "${state}" (${reply ?? 'no reply'}).`);
    }
  };
  return {
    url, credentialsFile, stop,
    down: () => command('down'),
    up: () => command('up'),
    clock: async (body) => {
      const response = await fetch(`${url}/admin/clock`, {
        method: 'POST', body: JSON.stringify(body),
        headers: { Authorization: `Bearer ${human}`, 'Content-Type': 'application/json' },
      });
      const reply = await response.json() as { ok: boolean; data: { time: string; paused: boolean; speed: number } };
      if (!response.ok || !reply.ok) throw new Error(`The platform refused the clock change: ${JSON.stringify(reply)}`);
      return reply.data;
    },
  };
}

/** Start a private Solar server with its own temporary database. */
export async function startServer(env: ServerEnv = {}, vsf?: VsfPlatform) {
  const port = await freePort();
  const url = `http://127.0.0.1:${port}`;
  // A developer's own platform settings never leak into a test; VSF mode passes the test's platform.
  const inherited = Object.fromEntries(Object.entries(process.env).filter(([key]) => !key.startsWith('SOLAR_VSF_')));
  const platform = vsf ? { SOLAR_VSF_URL: vsf.url, SOLAR_VSF_CREDENTIALS_FILE: vsf.credentialsFile } : {};
  const child = spawn('uv', ['run', '--locked', 'python', '-m', 'tests.serve_browser'], {
    stdio: ['ignore', 'inherit', 'inherit'],
    env: { ...inherited, ...env, ...platform, SOLAR_E2E_PORT: String(port) },
  });
  const stop = stopper(child);
  const deadline = Date.now() + READY_MS;
  for (;;) {
    if (child.exitCode !== null) throw new Error(`The browser test server exited with ${child.exitCode} before it was ready.`);
    const status = await fetch(`${url}/api/bootstrap`, { signal: AbortSignal.timeout(2_000) })
      .then((response) => response.status, () => undefined);
    if (status === 200) return { url, stop };
    if (Date.now() > deadline) {
      await stop();
      throw new Error(`The browser test server was not ready within ${READY_MS / 1000} s.`);
    }
    await new Promise((resolve) => setTimeout(resolve, 100));
  }
}

/** Every test gets a fresh server, so no test can observe another test's farm state. */
export const test = base.extend<{ serverEnv: ServerEnv; vsf: VsfPlatform | undefined; server: string }>({
  serverEnv: [{ SOLAR_E2E_SUPABASE: '1' }, { option: true }],
  /** The test's own platform in VSF mode (`test.use({ serverEnv: VSF })`), otherwise undefined. */
  vsf: async ({ serverEnv }, use) => {
    if (serverEnv.SOLAR_E2E_VSF !== '1') return use(undefined);
    const platform = await startVsfPlatform();
    try {
      await use(platform);
    } finally {
      await platform.stop();
    }
  },
  server: async ({ serverEnv, vsf }, use) => {
    const { url, stop } = await startServer(serverEnv, vsf);
    try {
      await use(url);
    } finally {
      await stop();
    }
  },
  baseURL: async ({ server }, use) => use(server),
});
