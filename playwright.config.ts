import { defineConfig } from '@playwright/test';

// Each test starts its own server and database through the fixture in tests/browser/server.ts.
// Every worker therefore runs a full farm simulation beside its browser: server startup counts
// toward each test, so tests get 60 s and UI assertions 10 s.
export default defineConfig({
  testDir: 'tests/browser',
  timeout: 60_000,
  expect: { timeout: 10_000 },
});
