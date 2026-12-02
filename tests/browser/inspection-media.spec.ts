import { expect, test } from '@playwright/test';
import { navigate } from './navigation';
import { spawn, type ChildProcess } from 'node:child_process';
import { createServer } from 'node:net';
import { once } from 'node:events';
import type { CaptureMetadata, FarmSnapshot } from '../../frontend/src/api';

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
  await page.goto(`${base}/?view=inspection#asset=B02-I03-M04-S01`);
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
  await page.goto(`${base}/?view=inspection#asset=B02-I03-M05-S01`);
  const viewer = page.getByRole('region', { name: 'Inspection media' });
  await viewer.getByRole('button', { name: 'Capture selected string' }).click();
  await expect(viewer.getByText('Inconclusive', { exact: true })).toBeVisible();
  await expect(viewer.getByText('Radiometry unavailable', { exact: true })).toBeVisible();
  await expect(viewer.getByText(/Reflection obscures the target/)).toBeVisible();
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBe(390);
  await navigate(page, 'Farm workspace');
  await page.getByRole('button', { name: 'Reset', exact: true }).click();
  await navigate(page, 'Field Ops');
  await expect(viewer.getByRole('img')).toHaveCount(0);
  await expect(viewer.getByText('No captures in this simulation run.')).toBeVisible();
});

test('reload an active inspection of an older capture and keep paging and reset scoped', async ({ page }) => {
  const asset = 'B02-I03-M04-S01';
  await page.goto(`${base}/?view=inspection#asset=${asset}`);
  const snapshot = await page.request.get(`${base}/api/farm/snapshot`);
  expect(snapshot.ok()).toBeTruthy();
  const { replay } = await snapshot.json() as FarmSnapshot;
  const captures: CaptureMetadata[] = [];
  for (let index = 0; index < 32; index++) {
    const response = await page.request.post(`${base}/api/inspection-media/captures`, {
      data: { asset_id: asset, simulation_run_id: replay!.run_id, context_epoch: replay!.context_epoch },
    });
    expect(response.status()).toBe(201);
    captures.push(await response.json() as CaptureMetadata);
  }
  const [oldest, nextOldest] = captures;
  await page.reload();
  const viewer = page.getByRole('region', { name: 'Inspection media' });
  const saved = viewer.getByRole('combobox', { name: 'Saved capture' });
  const older = viewer.getByRole('button', { name: 'Older captures' });
  await expect(saved.locator('option')).toHaveCount(30);
  await older.click();
  await saved.selectOption(oldest!.capture_id);
  await viewer.getByRole('button', { name: 'Run Field Ops' }).click();
  const report = viewer.getByRole('article', { name: 'Field Ops observation' });
  await expect(report.getByText('A visible patch', { exact: true })).toBeVisible();

  await page.reload();
  await expect(report.getByRole('heading', { name: 'Field Ops Manager' })).toBeVisible();
  await expect(report.getByText('A visible patch', { exact: true })).toBeVisible();
  await expect(viewer.getByRole('button', { name: 'Stop inspection' })).toBeEnabled();
  await expect(saved).toHaveValue(oldest!.capture_id);
  const expectedFrames = new Map([
    ['RGB wide', oldest!.views.rgb_wide], ['RGB detail', oldest!.views.rgb_detail],
    ['IR wide', oldest!.views.ir_wide], ['IR detail', oldest!.views.ir_detail],
  ]);
  for (const [label, frame] of expectedFrames) {
    const image = viewer.getByRole('img', { name: `${label} evidence` });
    await expect(image).toHaveAttribute('src', `/api/inspection-media/captures/${oldest!.capture_id}/frames/${frame}?demo_persona_id=alice`);
    await expect(image).toHaveJSProperty('naturalWidth', label.endsWith('wide') ? 960 : 720);
  }
  await older.click();
  await expect(saved.locator(`option[value="${nextOldest!.capture_id}"]`)).toHaveCount(1);
  await expect(saved.locator(`option[value="${oldest!.capture_id}"]`)).toHaveCount(1);
  await viewer.getByRole('button', { name: 'Stop inspection' }).click();
  await expect(report.getByText('Stopped', { exact: true })).toBeVisible();
  await expect(saved).toHaveValue(oldest!.capture_id);
  await navigate(page, 'Farm workspace');
  await page.getByRole('button', { name: 'Reset', exact: true }).click();
  await navigate(page, 'Field Ops');
  await expect(viewer.getByText('No captures in this simulation run.')).toBeVisible();
  await expect(viewer.getByRole('img')).toHaveCount(0);
  await expect(viewer.getByText('A visible patch', { exact: true })).toHaveCount(0);
  expect((await page.request.get(`${base}/api/inspection-media/captures/${oldest!.capture_id}`)).status()).toBe(404);
});
