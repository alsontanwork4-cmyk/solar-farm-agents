import { expect, test } from '@playwright/test';
import { spawn, type ChildProcess } from 'node:child_process';
import { createServer } from 'node:net';
import { once } from 'node:events';

let server: ChildProcess | undefined;
let base: string;

test.beforeAll(async () => {
  const listener = createServer().listen(0, '127.0.0.1');
  await once(listener, 'listening');
  const address = listener.address();
  if (typeof address !== 'object' || !address) throw new Error('Could not allocate an isolated catalog browser port.');
  await new Promise<void>((resolve) => listener.close(() => resolve()));
  base = `http://127.0.0.1:${address.port}`;
  server = spawn('uv', ['run', '--locked', 'python', '-m', 'tests.serve_browser'], {
    stdio: 'inherit',
    env: { ...process.env, SOLAR_E2E_PORT: String(address.port), SOLAR_CATALOG_BROWSER_FIXTURE: '1', SOLAR_LIVE_VISION: '0' },
  });
  await expect.poll(async () => (await fetch(`${base}/api/bootstrap`).catch(() => undefined))?.status).toBe(200);
});

test.afterAll(async () => {
  if (server?.exitCode !== null) return;
  const exited = once(server, 'exit');
  server.kill('SIGTERM');
  await exited;
});

test('browse the bound RGB and IR pairs with simulator provenance and qualified readings', async ({ page }) => {
  await page.goto(`${base}/#asset=B02-I03-M04-S01`);
  await page.getByRole('button', { name: 'Inspection media', exact: true }).click();
  const viewer = page.getByRole('region', { name: 'Inspection media' });
  await viewer.getByRole('button', { name: 'Capture selected string' }).click();
  await expect(viewer.getByRole('link', { name: 'B02-I03-M04-S01' })).toBeVisible();
  await expect(viewer.getByRole('link', { name: 'B02-I03-M04-S02' })).toBeVisible();
  for (const [label, width] of [['RGB wide', 960], ['RGB detail', 720], ['IR wide', 960], ['IR detail', 720]] as const) {
    await expect(viewer.getByRole('img', { name: `${label} evidence` })).toHaveJSProperty('naturalWidth', width);
  }
  await expect(viewer.getByText('Generated imagery', { exact: true })).toBeVisible();
  await expect(viewer.getByText('Simulated radiometry', { exact: true })).toBeVisible();
  await expect(viewer.getByText('19.25 °C', { exact: true })).toBeVisible();
  const saved = viewer.getByRole('combobox', { name: 'Saved capture' });
  const earlier = await saved.inputValue();
  const firstFrame = await viewer.getByRole('img', { name: 'RGB wide evidence' }).getAttribute('src');
  await viewer.getByRole('button', { name: 'Capture selected string' }).click();
  await expect(saved).not.toHaveValue(earlier);
  await saved.selectOption(earlier);
  await expect(viewer.getByRole('img', { name: 'RGB wide evidence' })).toHaveAttribute('src', firstFrame!);
  await viewer.getByRole('button', { name: 'Run Field Ops' }).click();
  await expect(viewer.getByText('Inspecting', { exact: true })).toBeVisible();
  await expect(viewer.getByText('A visible patch', { exact: true })).toBeVisible();
  await viewer.getByRole('button', { name: 'Stop inspection' }).click();
  await expect(viewer.getByText('Stopped', { exact: true })).toBeVisible();

  await page.getByLabel('Demo persona').selectOption('bob');
  await expect(viewer).toHaveCount(0);
});

test('show reflection as inconclusive and clear old captures when the replay resets', async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto(`${base}/#asset=B02-I03-M05-S01`);
  const viewer = page.getByRole('region', { name: 'Inspection media' });
  await viewer.getByRole('button', { name: 'Capture selected string' }).click();
  await expect(viewer.getByText('Inconclusive', { exact: true })).toBeVisible();
  await expect(viewer.getByText('Radiometry unavailable', { exact: true })).toBeVisible();
  await expect(viewer.getByText(/Reflection obscures the target/)).toBeVisible();
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(390);
  await page.getByRole('button', { name: 'Reset', exact: true }).click();
  await expect(viewer.getByRole('img')).toHaveCount(0);
  await expect(viewer.getByText('No captures in this simulation run.')).toBeVisible();
});
