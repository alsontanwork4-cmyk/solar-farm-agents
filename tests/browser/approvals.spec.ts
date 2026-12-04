import { expect, test, VSF, type Locator, type Page } from './server';
import { advance, platformWrite, SOILED } from './vsfPlatform';

// Review Focus 5: a human-only approval is visible to the operator at once and counts down in simulated time.
// The scripted model is off in VSF mode, so no agent decides anything here.
test.use({ serverEnv: VSF });

type Proposal = { command_id: string; approval_id: string };

function reading(scope: Locator, label: string) {
  return scope.locator('dt').filter({ hasText: new RegExp(`^${label}$`) }).locator('xpath=following-sibling::dd[1]');
}

const powerLimit = {
  type: 'inverter_power_limit', targets: ['plant-a'], reason: 'Grid operator curtailment request',
  params: { limit_kw: 1000, until: '2026-11-29T13:00:00+08:00' },
};

async function openApprovals(page: Page, persona = 'alice') {
  await page.goto(`/?view=farm&persona=${persona}`);
  const approvals = page.getByRole('region', { name: 'Approvals' });
  await expect(approvals.getByText('Nothing is waiting for the operator.')).toBeVisible();
  return approvals;
}

test('the operator approves a human-only power limit', async ({ page, vsf }) => {
  const approvals = await openApprovals(page);
  await advance(page, 45);
  // Both are human-only: a control command always is, and this cleaning's 30-day benefit is below its cost.
  const command = await platformWrite<Proposal>(vsf!, 'pe', '/api/v1/commands', powerLimit);
  const cleaning = await platformWrite<{ task_id: string; approval_id: string }>(vsf!, 'ops', '/api/v1/tasks', {
    type: 'robot_cleaning', targets: SOILED.slice(0, 2), reason: 'Confirmed soiling',
  });

  const needs = approvals.getByRole('list', { name: 'Needs operator' });
  const item = needs.getByRole('article', { name: `Approval ${command.approval_id}` });
  await expect(item).toBeVisible();
  await expect(item).toContainText(`Command ${command.command_id}`);
  await expect(item).toContainText('Platform Engineer');
  await expect(reading(item, 'Cost')).toHaveText('RM 0.00');
  await expect(reading(item, 'Projected 30-day benefit')).toHaveText('unknown');
  await expect(reading(item, 'Expiry')).toContainText('Expires in 2 h');
  await expect(item).toContainText('1,000 kW');

  const task = needs.getByRole('article', { name: `Approval ${cleaning.approval_id}` });
  await expect(task).toContainText(`Task ${cleaning.task_id}`);
  await expect(reading(task, 'Cost')).toHaveText('RM 100.00');
  await expect(reading(task, 'Projected 30-day benefit')).toHaveText(/^RM \d+\.\d\d$/);

  // The countdown follows the platform clock, not the wall clock.
  await advance(page, 15);
  await expect(reading(item, 'Expiry')).toContainText('Expires in 1 h 45 min');
  await expect(reading(item, 'Expiry')).toContainText('12:30 MYT');

  await item.getByRole('button', { name: 'Approve' }).click();
  await expect(needs.getByRole('article', { name: `Approval ${command.approval_id}` })).toHaveCount(0);
  await expect(needs.getByRole('article', { name: `Approval ${cleaning.approval_id}` })).toBeVisible();
  const decided = approvals.getByRole('list', { name: 'Decided' }).getByRole('article', { name: `Approval ${command.approval_id}` });
  await expect(decided.getByText('Approval · Approved', { exact: true })).toBeVisible();
  await expect(decided.getByText('Command · Applied', { exact: true })).toBeVisible();
});

test('only the operator sees decision buttons', async ({ page, vsf }) => {
  const approvals = await openApprovals(page, 'bob');
  const command = await platformWrite<Proposal>(vsf!, 'pe', '/api/v1/commands', powerLimit);
  const item = approvals.getByRole('list', { name: 'Needs operator' }).getByRole('article', { name: `Approval ${command.approval_id}` });
  await expect(item).toBeVisible();
  await expect(reading(item, 'Expiry')).toContainText('Expires in 2 h');
  await expect(item).toContainText('Only Operator Alice can approve or reject this.');
  await expect(item.getByRole('button')).toHaveCount(0);
});
