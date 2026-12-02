import { defineConfig } from '@playwright/test';

export default defineConfig({
  testDir: 'tests/browser',
  use: { baseURL: 'http://127.0.0.1:5187' },
  webServer: {
    command: 'uv run --locked python -m tests.serve_browser',
    url: 'http://127.0.0.1:5187',
    reuseExistingServer: false,
    gracefulShutdown: { signal: 'SIGTERM', timeout: 2_000 },
  },
});
