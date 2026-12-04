import { readFile } from 'node:fs/promises';
import { expect, test, VSF, type Page, type VsfPlatform } from './server';

// Review Focus 2: the platform goes down or restarts. Agents must not run on missing data and the
// UI must say so. The browser e2e server runs without a model (tests/serve_browser.py), so the
// runtime gate itself is proven by tests/test_vsf_runtime.py::test_runtime_pauses_when_platform_unhealthy;
// here the backend's own status (the gate's input) and every agent's displayed state are checked.
test.use({ serverEnv: VSF });

const BANNER = 'Platform unavailable — agents paused';

/** Publish an agent's display status on the platform as that role would (manual A46). */
async function publishStatus(vsf: VsfPlatform, role: 'pe' | 'ops' | 'mgr', status: string) {
  const tokens = JSON.parse(await readFile(vsf.credentialsFile, 'utf8')) as Record<string, string>;
  const response = await fetch(`${vsf.url}/api/v1/agents/${role}/status`, {
    method: 'POST', body: JSON.stringify({ status }),
    headers: { Authorization: `Bearer ${tokens[role]}`, 'Content-Type': 'application/json' },
  });
  expect(response.ok, `the platform accepted ${role} ${status}`).toBe(true);
}

const agent = (page: Page, label: string) =>
  page.getByRole('navigation', { name: 'Workspace' }).getByRole('button', { name: `${label} DM` });

test('a platform outage pauses agents and shows the banner until it comes back', async ({ page, vsf }) => {
  await page.goto('/?view=farm');
  await expect(page.getByRole('status', { name: 'Platform events' })).toHaveText('Live');
  await expect(page.getByText(BANNER)).toHaveCount(0);

  // A run in progress is shown on the agent from the platform's agent.status event.
  await publishStatus(vsf!, 'pe', 'thinking');
  await expect(agent(page, 'Platform Engineer').getByText('Thinking')).toBeVisible();

  await vsf!.down();
  const banner = page.getByRole('alert').filter({ hasText: BANNER });
  await expect(banner).toHaveText(BANNER);
  // The gate the role runtimes read reports the outage, and no agent is shown working on stale data.
  const status = await (await page.request.get('/api/vsf/status?demo_persona_id=alice')).json() as { platform: string };
  expect(status.platform).toBe('unavailable');
  for (const label of ['Platform Engineer', 'Field Ops Manager', 'Farm Manager']) {
    await expect(agent(page, label).getByText('Paused')).toBeVisible();
  }
  await expect(page.getByRole('navigation', { name: 'Workspace' }).getByText('Thinking')).toHaveCount(0);
  await expect(page.getByRole('status', { name: 'Event connection' })).toHaveText('Reconnecting');
  // The last confirmed farm state stays on screen.
  await expect(page.getByRole('article', { name: 'Plant status' })).toContainText('09:45');

  // The platform restarts on the same address: the banner clears and the events resume.
  await vsf!.up();
  await expect(banner).toHaveCount(0, { timeout: 20_000 });
  await expect(page.getByRole('status', { name: 'Event connection' })).toHaveText('Live', { timeout: 20_000 });
  await publishStatus(vsf!, 'pe', 'idle');
  await expect(agent(page, 'Platform Engineer').getByText(/Thinking|Paused/)).toHaveCount(0);
});

test('agent.status events reach the agent avatar and profile', async ({ page, vsf }) => {
  await page.goto('/');
  await expect(agent(page, 'Field Ops Manager')).toBeVisible();
  await publishStatus(vsf!, 'ops', 'walking');
  await expect(agent(page, 'Field Ops Manager').getByText('In the field')).toBeVisible();
  await agent(page, 'Field Ops Manager').click();
  const profile = page.getByRole('complementary', { name: 'Field Ops Manager profile' });
  await expect(profile.getByRole('status', { name: 'Agent status' })).toContainText('In the field');
  await publishStatus(vsf!, 'ops', 'idle');
  await expect(profile.getByRole('status', { name: 'Agent status' })).toContainText('Idle');
  await expect(agent(page, 'Field Ops Manager').getByText('In the field')).toHaveCount(0);
});

test.describe('without the platform', () => {
  // Default e2e mode: /api/vsf/status is disabled and the legacy simulator owns the farm.
  test.use({ serverEnv: { SOLAR_E2E_SUPABASE: '1' } });

  test('a server without the platform never shows the banner', async ({ page }) => {
    await page.goto('/?view=farm');
    await expect(page.getByRole('status', { name: 'Event connection' })).toHaveText('Connected');
    await expect(page.getByRole('status', { name: 'Replay state' })).toBeVisible();
    await expect(page.getByText(BANNER)).toHaveCount(0);
  });
});
