import { readFile } from 'node:fs/promises';
import { expect, type Page, type VsfPlatform } from './server';

/** An agent role of the platform; its token stays in this Node process and never reaches the browser. */
export type PlatformRole = 'pe' | 'ops' | 'mgr';

/** Write to the platform directly as an agent role, for example to create a propose_command as pe. */
export async function platformWrite<T = Record<string, unknown>>(vsf: VsfPlatform, role: PlatformRole, path: string, body: unknown) {
  const tokens = JSON.parse(await readFile(vsf.credentialsFile, 'utf8')) as Record<string, string>;
  const response = await fetch(`${vsf.url}${path}`, {
    method: 'POST', body: JSON.stringify(body),
    headers: { Authorization: `Bearer ${tokens[role]}`, 'Content-Type': 'application/json' },
  });
  const reply = await response.json() as { ok: boolean; data: T };
  expect(reply.ok, `${role} POST ${path}: ${JSON.stringify(reply)}`).toBe(true);
  return reply.data;
}

/** Move the platform clock forward as the operator, through the app's gateway. */
export async function advance(page: Page, minutes: number) {
  const moved = await page.request.post('/api/vsf/admin/clock?demo_persona_id=alice', { data: { advance_minutes: minutes } });
  expect(moved.ok()).toBe(true);
}

/** The pinned fixture: INV-09.PV07–PV12 are soiled; R-09 cleans them. */
export const SOILED = ['INV-09.PV07', 'INV-09.PV08', 'INV-09.PV09', 'INV-09.PV10', 'INV-09.PV11', 'INV-09.PV12'];
