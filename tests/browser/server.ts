import { spawn } from 'node:child_process';
import { once } from 'node:events';
import { createServer } from 'node:net';
import { test as base } from '@playwright/test';

export { expect } from '@playwright/test';
export type { APIRequestContext, APIResponse, Locator, Page, Request } from '@playwright/test';

/** Scenario switches read by tests/serve_browser.py, for example `{ SOLAR_E2E_PLATFORM: '1' }`. */
export type ServerEnv = Record<string, string>;

export const PLATFORM: ServerEnv = { SOLAR_E2E_PLATFORM: '1' };
export const MANAGER: ServerEnv = { ...PLATFORM, SOLAR_E2E_MANAGER: '1' };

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

/** Start a private Solar server with its own temporary database. */
export async function startServer(env: ServerEnv = {}) {
  const port = await freePort();
  const url = `http://127.0.0.1:${port}`;
  const child = spawn('uv', ['run', '--locked', 'python', '-m', 'tests.serve_browser'], {
    stdio: ['ignore', 'inherit', 'inherit'],
    env: { ...process.env, ...env, SOLAR_E2E_PORT: String(port) },
  });
  const exited = once(child, 'exit');
  const stop = async () => {
    if (child.exitCode !== null || child.signalCode !== null) return;
    child.kill('SIGTERM');
    const timer = setTimeout(() => child.kill('SIGKILL'), STOP_MS);
    await exited;
    clearTimeout(timer);
  };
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
export const test = base.extend<{ serverEnv: ServerEnv; server: string }>({
  serverEnv: [{ SOLAR_E2E_SUPABASE: '1' }, { option: true }],
  server: async ({ serverEnv }, use) => {
    const { url, stop } = await startServer(serverEnv);
    try {
      await use(url);
    } finally {
      await stop();
    }
  },
  baseURL: async ({ server }, use) => use(server),
});
