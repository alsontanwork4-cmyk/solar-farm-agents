import { defineConfig } from '@playwright/test';

// Each test starts its own server and database through the fixture in tests/browser/server.ts.
// Every worker therefore runs a full farm simulation beside its browser, so UI assertions get 10 s.
export default defineConfig({
  testDir: 'tests/browser',
  expect: { timeout: 10_000 },
});
