import { expect, test, VSF, type Locator } from './server';
import { advance, platformWrite, SOILED } from './vsfPlatform';

// The fixture bundle detects soiling on INV-09.PV07–PV12 at 10:25 MYT; the clock starts paused at 09:45.
test.use({ serverEnv: VSF });

/** The value a <dl> shows beside its label. */
function reading(scope: Locator, label: string) {
  return scope.locator('dt').filter({ hasText: new RegExp(`^${label}$`) }).locator('xpath=following-sibling::dd[1]');
}

test('anomaly opens an incident card', async ({ page, vsf }) => {
  await page.goto('/?view=farm');
  const incidents = page.getByRole('region', { name: 'Incidents' });
  await expect(incidents.getByText('No incidents have been opened.')).toBeVisible();
  await expect(page.getByRole('button', { name: 'Case queue' })).toContainText('0');

  await advance(page, 45);
  const row = incidents.getByRole('link', { name: /INV-09 strings below baseline/ });
  await expect(row).toBeVisible();
  await expect(row).toContainText(/INC-\d+/);
  await expect(row).toContainText('Incident · Open');
  await expect(row).toContainText('Platform Engineer');
  // The sidebar counts the platform's open incidents.
  await expect(page.getByRole('button', { name: 'Case queue' })).toContainText('1');

  await row.click();
  await expect(page).toHaveURL(/case=INC-\d+/);
  const card = page.getByRole('article', { name: /^Incident INC-\d+/ });
  await expect(card).toBeVisible();
  // Incident, anomaly and task states are separate badges (manual §1.5), never one "done" mark.
  await expect(card.getByText('Incident · Open', { exact: true })).toBeVisible();
  await expect(card.getByText('Anomaly · Open', { exact: true })).toBeVisible();
  await expect(reading(card, 'Assignee')).toHaveText('Platform Engineer');
  await expect(reading(card, 'Estimated loss')).toHaveText('unknown');
  await expect(reading(card, 'Targets')).toContainText('INV-09.PV07');
  await expect(card.getByText(/Shows the latest 50 timeline entries only/)).toBeVisible();
  const timeline = card.getByRole('list', { name: 'Incident timeline' });
  await expect(timeline).toContainText('Status set to Open');
  // The gateway's own reads are echoed into the platform timeline; they are not shown as work.
  await expect(timeline).not.toContainText('get_incident');

  // A drone inspection that cannot fly yet: queued, with the platform's waiting reason.
  const incidentId = (await card.getAttribute('data-incident'))!;
  const task = await platformWrite<{ task_id: string }>(vsf!, 'ops', '/api/v1/tasks', {
    type: 'drone_inspection', targets: [SOILED[0]], incident_id: incidentId, reason: 'Inspect the weakest string',
  });
  const linked = card.getByRole('article', { name: `Task ${task.task_id}` });
  await expect(linked).toBeVisible();
  await expect(linked.getByText('Task · Queued', { exact: true })).toBeVisible();
  await expect(linked).toContainText('Flight weather is unavailable');
  await expect(linked).toContainText('No result yet');
  // The incident is still open: a task state never stands in for the incident's.
  await expect(card.getByText('Incident · Open', { exact: true })).toBeVisible();
});

test('a task result never claims a photo it does not have', async ({ page, vsf }) => {
  await page.goto('/?view=farm');
  await advance(page, 45);
  const row = page.getByRole('region', { name: 'Incidents' }).getByRole('link', { name: /INV-09 strings below baseline/ });
  await expect(row).toBeVisible();
  const incidentId = (await row.getAttribute('data-incident'))!;
  const task = await platformWrite<{ task_id: string; created_at: string }>(vsf!, 'ops', '/api/v1/tasks', {
    type: 'drone_inspection', targets: SOILED, incident_id: incidentId, reason: 'Inspect the block',
  });
  // The fixture weather keeps the drone grounded, so stand in the platform's completed reply (pinned example shape).
  await page.route(`**/api/vsf/tasks/${task.task_id}?*`, (route) => route.fulfill({
    json: {
      ok: true, summary: `Task ${task.task_id} status and observed result.`, as_of: '2026-11-29T10:36:00+08:00',
      data: {
        task_id: task.task_id, type: 'drone_inspection', targets: SOILED, asset_id: 'D-01', incident_id: incidentId,
        status: 'completed', progress: 1, eta: '2026-11-29T10:36:00+08:00', started_at: '2026-11-29T10:30:00+08:00',
        completed_at: '2026-11-29T10:36:00+08:00', created_by: 'ops', created_at: task.created_at, approval_id: null,
        result: { finding: 'soiling', coverage: 0.79, cracks: false, hotspots: 0, image_url: null },
      },
    },
  }));
  await row.click();
  const linked = page.getByRole('article', { name: `Task ${task.task_id}` });
  await expect(linked.getByText('Task · Completed', { exact: true })).toBeVisible();
  await expect(reading(linked, 'Finding')).toHaveText('Soiling');
  await expect(reading(linked, 'Coverage')).toHaveText('79 %');
  await expect(reading(linked, 'Hotspots')).toHaveText('0');
  await expect(linked.getByText('No image: the platform reports structured findings only.')).toBeVisible();
  await expect(linked.getByRole('img')).toHaveCount(0);
  await expect(linked.getByRole('link', { name: /photo|image/i })).toHaveCount(0);
  // A completed task does not resolve the incident or close the anomaly.
  const card = page.getByRole('article', { name: /^Incident INC-\d+/ });
  await expect(card.getByText('Incident · Open', { exact: true })).toBeVisible();
  await expect(card.getByText('Anomaly · Open', { exact: true })).toBeVisible();
});
