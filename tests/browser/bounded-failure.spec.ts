import { mkdir, writeFile } from 'node:fs/promises';
import { expect, test } from '@playwright/test';
import type { CaseDetail, CaseQueueData, ChatTurn } from '../../frontend/src/api';

test.use({ baseURL: `http://127.0.0.1:${Number(process.env.SOLAR_E2E_PORT ?? '5187') + 2}` });

test('shows blocked prerequisites, partial output and runtime allowances in the case and conversation', async ({ page }) => {
  test.skip(process.env.SOLAR_BOUNDED_FAILURE_BROWSER !== '1', 'Controlled bounded failure fixture');
  test.setTimeout(90_000);
  await page.setViewportSize({ width: 1440, height: 1050 });
  await page.goto('/?view=farm');
  await page.getByRole('button', { name: 'Start', exact: true }).click();
  await page.getByRole('link', { name: /Production concern.*B02-I03/ }).first().click({ timeout: 20_000 });
  const timeline = page.getByRole('region', { name: 'Case timeline' });
  const diagnostic = timeline.getByRole('article', { name: 'Platform Engineer diagnosis' });
  await expect(diagnostic.getByRole('status')).toContainText('output remained unvalidated', { timeout: 30_000 });
  await expect(timeline.getByRole('article', { name: 'Farm Manager decision' })).toContainText('Blocked');
  await expect(timeline.getByText('Operator review and a validated diagnostic are required to proceed.', { exact: false })).toBeVisible();
  await diagnostic.getByText('Partial, unvalidated output', { exact: true }).click();
  await expect(diagnostic.getByText(/Second assessment/)).toBeVisible();
  await expect(diagnostic.getByText(/First assessment/)).toBeVisible();
  await diagnostic.getByText('Runtime and usage · 3/12 model requests · 1/24 tool attempts', { exact: true }).click();
  await expect(diagnostic.getByText(/AI allowance used/)).toBeVisible();

  const question = 'Explain the incomplete farm reading.';
  await page.getByRole('button', { name: 'Conversation', exact: true }).click();
  const conversation = page.getByRole('region', { name: 'Solar Operations' });
  await conversation.getByRole('textbox', { name: 'Message' }).fill(question);
  await conversation.getByRole('button', { name: 'Send', exact: true }).click();
  const turn = conversation.getByRole('article').filter({ hasText: question });
  await expect(turn.getByText(/exhausted the reserved output tokens/)).toBeVisible({ timeout: 30_000 });
  await expect(turn.getByText('Partial, unvalidated reply', { exact: true })).toBeVisible();
  await expect(turn.getByText('Available context covers FARM-01.', { exact: true })).toBeVisible();
  await turn.getByText('Runtime and usage · 2/12 model requests · 1/24 tool attempts', { exact: true }).click();
  await expect(turn.getByText(/AI allowance used/)).toBeVisible();
  const evidenceDirectory = process.env.SOLAR_SOL26_BROWSER_EVIDENCE;
  if (evidenceDirectory) {
    const cases = await (await page.request.get('/api/cases')).json() as CaseQueueData;
    const selected = cases.cases.find(({ asset_id, category }) => asset_id === 'B02-I03' && category === 'equipment');
    expect(selected).toBeDefined();
    const detail = await (await page.request.get(`/api/cases/${selected?.id}`)).json() as CaseDetail;
    const chat = await (await page.request.get('/api/conversations/solar-operations/messages')).json() as { turns: ChatTurn[] };
    const step = detail.tasks.find(({ kind }) => kind === 'diagnostic');
    const dependent = detail.tasks.find(({ kind }) => kind === 'decision');
    const conversation = chat.turns.find(({ request }) => request.text === question);
    expect(step?.last_outcome?.code).toBe('invalid_output');
    expect(conversation?.task?.code).toBe('output_limit');
    await mkdir(evidenceDirectory, { recursive: true });
    await diagnostic.screenshot({ path: `${evidenceDirectory}/case-partial.png` });
    await turn.screenshot({ path: `${evidenceDirectory}/conversation-partial.png` });
    await writeFile(`${evidenceDirectory}/controlled-recording.json`, JSON.stringify({
      source_sha: process.env.SOLAR_SOL26_SOURCE_SHA,
      fixture: 'controlled browser Responses and native Solar MCP',
      case_outcome: step?.last_outcome,
      dependent: { state: dependent?.state, wait_condition: dependent?.wait_condition },
      active_holds: detail.holds?.filter(({ released_at }) => !released_at).map(({ kind, reason, clearing_condition }) =>
        ({ kind, reason, clearing_condition })),
      case_runtime: step?.runtime_observed,
      chat_outcome: { state: conversation?.task?.state, code: conversation?.task?.code, detail: conversation?.task?.detail },
      chat_runtime: conversation?.runtime_observed,
    }, null, 2) + '\n');
    const summarize = (runtime: CaseDetail['tasks'][number]['runtime_observed']) => ({
      request_count: runtime?.requests.length,
      tool_attempts: runtime?.tools.map(({ operation, status, code, evidence_id }) => ({ operation, status, code, evidence_id })),
      root_model_limit: runtime?.root_model_limit,
      root_tool_limit: runtime?.root_tool_limit,
      accounted_microusd: runtime?.accounted_microusd,
      unconfirmed_microusd: runtime?.unconfirmed_microusd,
      partial_output_retained: Boolean(runtime?.partial_output),
      prior_unvalidated_outputs_retained: runtime?.prior_partial_outputs?.length ?? 0,
    });
    await writeFile(`${evidenceDirectory}/sanitized-trace.json`, JSON.stringify({
      source_sha: process.env.SOLAR_SOL26_SOURCE_SHA,
      case: { stop: step?.last_outcome, required_change: dependent?.wait_condition, ...summarize(step?.runtime_observed) },
      conversation: { stop: conversation?.task?.code, detail: conversation?.task?.detail,
        ...summarize(conversation?.runtime_observed) },
    }, null, 2) + '\n');
  }
  await page.reload();
  await expect(turn.getByText('Partial, unvalidated reply', { exact: true })).toBeVisible();
});
