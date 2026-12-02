import createClient from 'openapi-fetch';
import type { components, paths } from './api.generated';

export type Asset = components['schemas']['Asset'];
export type Bootstrap = components['schemas']['Bootstrap'];
export type FarmSnapshot = components['schemas']['FarmSnapshot'];
export type Observation = components['schemas']['Observation'];
export type FarmEvent = components['schemas']['FarmEvent'];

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

export type ReplayClock = components['schemas']['ReplayClock'];
export type ReplayAction = paths['/api/scenarios/{scenario_id}/{action}']['post']['parameters']['path']['action'];
export type ObservationFrame = components['schemas']['ObservationFrame'];

export async function commandReplay(persona: string, clock: ReplayClock, action: ReplayAction) {
  const { data, response } = await api.POST('/api/scenarios/{scenario_id}/{action}', {
    params: { path: { scenario_id: clock.scenario_id, action }, query: { demo_persona_id: persona } },
    body: { run_id: clock.run_id, version: clock.version },
  });
  if (!data) throw new Error(response.status === 409
    ? 'The replay changed. Review the current state before trying again.'
    : 'Could not change the replay state.');
  return data;
}

export async function loadReplayHistory(
  persona: string, scenario: ReplayClock['scenario_id'], runId: string, tick: number,
  fromTick: number, signal: AbortSignal,
) {
  const { data } = await api.GET('/api/scenarios/{scenario_id}/history', {
    params: {
      path: { scenario_id: scenario },
      query: {
        demo_persona_id: persona, run_id: runId, from_tick: fromTick,
        through_tick: tick, limit: 60,
      },
    },
    cache: 'no-store', signal,
  });
  if (!data) throw new Error('Could not load replay measurements.');
  return data;
}
