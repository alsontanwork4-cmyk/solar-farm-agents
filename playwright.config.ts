import { defineConfig } from '@playwright/test';

const baseURL = `http://127.0.0.1:${process.env.SOLAR_E2E_PORT ?? '5187'}`;

export default defineConfig({
  testDir: 'tests/browser',
  use: { baseURL },
  webServer: {
    command: 'uv run --locked python -m tests.serve_browser',
    url: baseURL,
    reuseExistingServer: false,
    gracefulShutdown: { signal: 'SIGTERM', timeout: 2_000 },
  },
});
