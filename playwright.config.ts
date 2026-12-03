import { defineConfig } from '@playwright/test';

const port = Number(process.env.SOLAR_E2E_PORT ?? '5187');
const baseURL = `http://127.0.0.1:${port}`;

export default defineConfig({
  testDir: 'tests/browser',
  use: { baseURL },
  webServer: [{
    command: 'uv run --locked python -m tests.serve_browser',
    url: baseURL,
    env: { SOLAR_E2E_SUPABASE: '1' },
    reuseExistingServer: false,
    gracefulShutdown: { signal: 'SIGTERM', timeout: 2_000 },
  }, {
    command: 'uv run --locked python -m tests.serve_browser',
    url: `http://127.0.0.1:${port + 1}`,
    env: { SOLAR_E2E_PORT: String(port + 1), SOLAR_E2E_CASES: '1', SOLAR_LIVE_VISION: '0' },
    reuseExistingServer: false,
    gracefulShutdown: { signal: 'SIGTERM', timeout: 2_000 },
  }, {
    command: 'uv run --locked python -m tests.serve_browser',
    url: `http://127.0.0.1:${port + 2}`,
    env: { SOLAR_E2E_PORT: String(port + 2), SOLAR_E2E_PLATFORM: '1' },
    reuseExistingServer: false,
    gracefulShutdown: { signal: 'SIGTERM', timeout: 2_000 },
  }, {
    command: 'uv run --locked python -m tests.serve_browser',
    url: `http://127.0.0.1:${port + 3}`,
    env: { SOLAR_E2E_PORT: String(port + 3), SOLAR_E2E_PLATFORM: '1', SOLAR_E2E_INSPECTIONS: '1' },
    reuseExistingServer: false,
    gracefulShutdown: { signal: 'SIGTERM', timeout: 2_000 },
  }, {
    command: 'uv run --locked python -m tests.serve_browser',
    url: `http://127.0.0.1:${port + 4}`,
    env: { SOLAR_E2E_PORT: String(port + 4), SOLAR_E2E_RECOVERY: '1', SOLAR_LIVE_VISION: '0' },
    reuseExistingServer: false,
    gracefulShutdown: { signal: 'SIGTERM', timeout: 2_000 },
  }, {
    command: 'uv run --locked python -m tests.serve_browser',
    url: `http://127.0.0.1:${port + 5}`,
    env: { SOLAR_E2E_PORT: String(port + 5), SOLAR_E2E_PLATFORM: '1', SOLAR_E2E_MANAGER: '1' },
    reuseExistingServer: false,
    gracefulShutdown: { signal: 'SIGTERM', timeout: 2_000 },
  }, {
    command: 'uv run --locked python -m tests.serve_browser',
    url: `http://127.0.0.1:${port + 6}`,
    env: { SOLAR_E2E_PORT: String(port + 6), SOLAR_E2E_PLATFORM: '1', SOLAR_E2E_MANAGER: '1', SOLAR_E2E_SOILING: '1' },
    reuseExistingServer: false,
    gracefulShutdown: { signal: 'SIGTERM', timeout: 2_000 },
  }, {
    command: 'uv run --locked python -m tests.serve_browser',
    url: `http://127.0.0.1:${port + 7}`,
    env: { SOLAR_E2E_PORT: String(port + 7), SOLAR_LIVE_VISION: '0' },
    reuseExistingServer: false,
    gracefulShutdown: { signal: 'SIGTERM', timeout: 2_000 },
  }, {
    command: 'uv run --locked python -m tests.serve_browser',
    url: `http://127.0.0.1:${port + 11}`,
    env: { SOLAR_E2E_PORT: String(port + 11), SOLAR_LIVE_VISION: '0' },
    reuseExistingServer: false,
    gracefulShutdown: { signal: 'SIGTERM', timeout: 2_000 },
  }, ...(process.env.SOLAR_TEST_STRING_FAULT === '1' ? [{
    command: 'uv run --locked python -m tests.serve_browser',
    url: `http://127.0.0.1:${port + 8}`,
    env: { SOLAR_E2E_PORT: String(port + 8), SOLAR_E2E_PLATFORM: '1', SOLAR_E2E_MANAGER: '1', SOLAR_E2E_STRING_FAULT: '1' },
    reuseExistingServer: false,
  }] : []), ...(process.env.SOLAR_TEST_INVERTER === '1' ? [{
    command: 'uv run --locked python -m tests.serve_browser',
    url: `http://127.0.0.1:${port + 9}`,
    env: { SOLAR_E2E_PORT: String(port + 9), SOLAR_E2E_PLATFORM: '1', SOLAR_E2E_MANAGER: '1', SOLAR_E2E_INVERTER: '1' },
    reuseExistingServer: false,
  }, {
    command: 'uv run --locked python -m tests.serve_browser',
    url: `http://127.0.0.1:${port + 10}`,
    env: { SOLAR_E2E_PORT: String(port + 10), SOLAR_E2E_PLATFORM: '1', SOLAR_E2E_MANAGER: '1',
      SOLAR_E2E_INVERTER: '1', SOLAR_E2E_INVERTER_STOP: '1' },
    reuseExistingServer: false,
  }] : []), ...(process.env.SOLAR_TEST_WEATHER === '1' ? [{
    command: 'uv run --locked python -m tests.serve_browser',
    url: `http://127.0.0.1:${port + 12}`,
    env: { SOLAR_E2E_PORT: String(port + 12), SOLAR_E2E_PLATFORM: '1', SOLAR_E2E_MANAGER: '1', SOLAR_E2E_WEATHER: '1' },
    reuseExistingServer: false,
  }] : []), ...(process.env.SOLAR_TEST_SENSOR_COMMS === '1' ? [{
    command: 'uv run --locked python -m tests.serve_browser',
    url: `http://127.0.0.1:${port + 13}`,
    env: { SOLAR_E2E_PORT: String(port + 13), SOLAR_E2E_PLATFORM: '1', SOLAR_E2E_MANAGER: '1', SOLAR_E2E_SENSOR_COMMS: '1' },
    reuseExistingServer: false,
  }] : [])],
});
