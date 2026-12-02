import { expect, test, type Page } from '@playwright/test';
import type { CaseDetail } from '../../frontend/src/api';
import { navigate } from './navigation';

test.use({ baseURL: `http://127.0.0.1:${Number(process.env.SOLAR_E2E_PORT ?? '5187') + 11}` });

async function direction(page: Page, name: string, option: 'clean' | 'wait', words: string) {
  const thread = page.getByRole('region', { name, exact: true });
  await thread.getByLabel('Message purpose').selectOption('steer');
  await thread.getByLabel('Case direction').selectOption(option);
  await thread.getByRole('textbox', { name: 'Message', exact: true }).fill(words);
  await thread.getByRole('button', { name: 'Send', exact: true }).click();
  await expect(thread.getByRole('article').filter({ hasText: words }).getByText(/^Recorded ·/)).toBeVisible();
}

test('Bob and Alice route competing group and private directions through the shared case controls', async ({
  page, browser, baseURL,
}) => {
  const bobContext = await browser.newContext({ baseURL });
  const bob = await bobContext.newPage();
  try {
    const { replay } = await (await page.request.get('/api/farm/snapshot')).json();
    const created = await page.request.post('/api/conversations/solar-operations/messages', { data: {
      client_message_id: 'sol20-browser-case', context_epoch: replay.context_epoch,
      intent: 'investigate', asset_id: 'B04', text: 'Investigate this block.',
    } });
    expect(created.status()).toBe(202);
    const { case_id: caseId } = await created.json();
    await Promise.all([page.setViewportSize({ width: 1440, height: 950 }), bob.setViewportSize({ width: 1440, height: 950 })]);
    await Promise.all([page.goto('/?view=farm'), bob.goto('/?view=farm&persona=bob')]);
    for (const identity of [page, bob]) {
      await expect(identity.getByRole('status', { name: 'Event connection' })).toHaveText('Connected');
      await identity.getByRole('region', { name: 'Case queue' }).getByRole('link', { name: /Production concern.*B04/ }).click();
    }
    await bob.getByRole('button', { name: 'Conversation', exact: true }).click();
    const refreshed = page.waitForResponse(async (response) => {
      if (new URL(response.url()).pathname !== '/api/cases/' + caseId || !response.ok()) return false;
      const view: CaseDetail = await response.json();
      return view.instructions?.some((item) => item.actor_id === 'bob' && item.state === 'acknowledged') ?? false;
    });
    await direction(bob, 'Solar Operations', 'clean', 'Clean this block when authorized.');
    await refreshed;
    await navigate(bob, 'Farm workspace');
    const controls = page.getByRole('region', { name: 'Case controls' });
    const bobControls = bob.getByRole('region', { name: 'Case controls' });
    await expect(controls.getByText(/Assignment revision/)).toHaveCount(0);
    await page.getByRole('button', { name: 'Field Ops Manager DM', exact: true }).click();
    const getCase = async (): Promise<CaseDetail> => (await page.request.get('/api/cases/' + caseId)).json();
    const privateWords = 'Wait. Private crew marker SOL20-BROWSER.';
    await direction(page, 'Field Ops Manager DM', 'wait', privateWords);
    await navigate(page, 'Farm workspace');
    await expect(controls.getByText('Waiting for Operator Alice')).toBeVisible();
    await expect(bobControls.getByText('Waiting for Operator Alice')).toBeVisible();
    await expect(bobControls.getByText(/Engineer Bob requested cleaning/)).toBeVisible();
    await expect(bobControls.getByText(/Operator Alice requested a wait/)).toBeVisible();
    await expect(bobControls.getByLabel('Operator decision')).toHaveCount(0);
    await expect(bob.getByText(privateWords)).toHaveCount(0);
    expect(JSON.stringify(await getCase())).not.toContain(privateWords);

    await bobControls.getByRole('button', { name: 'Stop case', exact: true }).click();
    await expect(controls.getByText('Case stopped', { exact: true })).toBeVisible();
    await controls.getByLabel('Operator decision').selectOption('clean');
    await controls.getByRole('button', { name: 'Confirm decision' }).click();
    await expect(controls.getByText(/Operator Alice answered a conflict request/)).toBeVisible();
    await expect(controls.getByText('Case stopped', { exact: true })).toBeVisible();
    await expect(controls.getByRole('button', { name: 'Resume case', exact: true })).toBeDisabled();
    expect((await getCase()).holds?.filter((hold) => !hold.released_at).map((hold) => hold.kind)).toEqual([
      'evidence', 'user_stop',
    ]);
    await bob.reload();
    await expect(bob.getByRole('status', { name: 'Event connection' })).toHaveText('Connected');
    await expect(bobControls.getByText('Case stopped', { exact: true })).toBeVisible();
  } finally {
    await bobContext.close();
  }
});
