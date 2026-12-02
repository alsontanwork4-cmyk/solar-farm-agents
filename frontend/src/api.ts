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
