import createClient from 'openapi-fetch';
import type { components, paths } from './api.generated';

export type Asset = components['schemas']['Asset'];
export type Bootstrap = components['schemas']['Bootstrap'];
export type FarmSnapshot = components['schemas']['FarmSnapshot'];
export type Observation = components['schemas']['Observation'];
export type FarmEvent = components['schemas']['FarmEvent'];
export type FieldOpsRun = components['schemas']['FieldOpsRun'];
export type Fixture = components['schemas']['Fixture'];

const api = createClient<paths>();

export async function loadBootstrap(persona: string, signal: AbortSignal) {
  const { data, response } = await api.GET('/api/bootstrap', {
    params: { query: { demo_persona_id: persona } }, signal, cache: 'no-store',
  });
  if (!data) throw new Error(response.status === 403 ? 'This demo identity is unavailable.' : 'Could not load the workspace.');
  return data;
}

export async function loadSnapshot(persona: string, asset: string | undefined, signal: AbortSignal) {
  const { data, response } = await api.GET('/api/farm/snapshot', {
    params: { query: { demo_persona_id: persona, asset_id: asset } }, signal, cache: 'no-store',
  });
  if (!data) throw new Error(response.status === 404 ? 'This asset is unavailable.' : 'Could not load farm data.');
  return data;
}

export function openEvents(persona: string, after: number) {
  const path = '/api/events' satisfies keyof paths;
  const query = { demo_persona_id: persona, after } satisfies paths[typeof path]['get']['parameters']['query'];
  const params = new URLSearchParams({ demo_persona_id: query.demo_persona_id, after: String(query.after) });
  return new EventSource(`${path}?${params}`);
}

export async function loadFieldOps(persona: string, signal: AbortSignal) {
  const options = { params: { query: { demo_persona_id: persona } }, signal, cache: 'no-store' } as const;
  const [fixtures, latest] = await Promise.all([
    api.GET('/api/field-ops/fixtures', options),
    api.GET('/api/field-ops/runs/latest', options),
  ]);
  if (!fixtures.data || !latest.response.ok) throw new Error('Could not load Field Ops.');
  return { fixtures: fixtures.data, latest: latest.data ?? undefined };
}

export function frameUrl(persona: string, frameId: string) {
  const path = '/api/field-ops/frames/{frame_id}' satisfies keyof paths;
  return `${path.replace('{frame_id}', encodeURIComponent(frameId))}?${new URLSearchParams({ demo_persona_id: persona })}`;
}

export async function startFieldOps(persona: string, fixtureId: Fixture['id']) {
  const { data, error } = await api.POST('/api/field-ops/runs', {
    params: { query: { demo_persona_id: persona } }, body: { fixture_id: fixtureId },
  });
  if (!data) throw new Error(typeof error?.detail === 'string' ? error.detail : 'Could not start the inspection.');
  return data;
}

export async function stopFieldOps(persona: string, runId: string) {
  const { data } = await api.POST('/api/field-ops/runs/{run_id}/stop', {
    params: { path: { run_id: runId }, query: { demo_persona_id: persona } },
  });
  if (!data) throw new Error('Could not stop the inspection.');
  return data;
}
