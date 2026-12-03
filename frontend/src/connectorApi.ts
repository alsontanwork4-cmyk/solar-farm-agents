import createClient from 'openapi-fetch';
import type { components, paths } from './api.generated';

export type SnapshotConfig = components['schemas']['SnapshotConfig'];
export type SnapshotConnector = components['schemas']['SnapshotConnector'];
export type SimulatorConnector = components['schemas']['SimulatorConnector'];
export type SnapshotGrant = components['schemas']['SnapshotGrant'];
export type SnapshotEdit = Omit<components['schemas']['ConnectorEdit'], 'replace_snapshot'> & { replace_snapshot?: boolean };
export type ImportedObservation = components['schemas']['ImportedObservation'];
export type InspectionImportConfig = components['schemas']['InspectionImportConfig'];
export type InspectionImportConnector = components['schemas']['InspectionImportConnector'];
export type ImportedCapture = components['schemas']['ImportedCapture'];
export type ImportedFrame = components['schemas']['ImportedFrame'];
export type ImportedSelection = { snapshot: Omit<ImportedCapture, 'originals' | 'frames'>; frame: ImportedFrame; original: ImportedCapture['originals'][number] };
export type SnapshotPreview = components['schemas']['SnapshotPreview'];
export type MCPConnector = components['schemas']['MCPConnector'];
export type MCPSetup = components['schemas']['MCPSetup'];
export type SupabaseConnector = components['schemas']['SupabaseConnector'];
export type SupabaseSetup = components['schemas']['SupabaseSetup'];
export type SupabaseProject = components['schemas']['SupabaseProject'];
export type RemoteMCPConnector = components['schemas']['RemoteMCPConnector'];
export type RemoteMCPSetup = components['schemas']['RemoteMCPSetup'];
export type RemoteTool = components['schemas']['RemoteTool'];

const api = createClient<paths>();

function fail(error: unknown, message: string): never {
  if (error && typeof error === 'object' && 'detail' in error) {
    const { detail } = error;
    if (detail && typeof detail === 'object' && 'detail' in detail && typeof detail.detail === 'string') {
      throw new Error(detail.detail);
    }
    if (Array.isArray(detail) && detail.length && typeof detail[0]?.msg === 'string') {
      throw new Error(detail[0].msg);
    }
  }
  throw new Error(message);
}

export async function loadConnectors(persona: string, signal: AbortSignal) {
  const { data, error } = await api.GET('/api/connectors', {
    params: { query: { demo_persona_id: persona } }, signal, cache: 'no-store',
  });
  return data ?? fail(error, 'Could not load connectors.');
}

export async function saveConnector(persona: string,
  body: SnapshotConfig | InspectionImportConfig | MCPSetup | SupabaseSetup | RemoteMCPSetup) {
  const { data, error } = await api.POST('/api/connectors', { params: { query: { demo_persona_id: persona } }, body });
  return data ?? fail(error, 'Could not save this connector.');
}

export async function editConnector(persona: string, source_id: string, body: SnapshotEdit) {
  const { data, error } = await api.PATCH('/api/connectors/{source_id}', {
    params: { path: { source_id }, query: { demo_persona_id: persona } }, body: { replace_snapshot: false, ...body },
  });
  return data ?? fail(error, 'Could not update this connector.');
}

export async function testConnector(persona: string, connector: SnapshotConnector, file?: File) {
  const { data, error } = await api.POST('/api/connectors/{source_id}/test', {
    params: { path: { source_id: connector.id },
      query: { demo_persona_id: persona, config_revision: connector.configuration_revision } },
    headers: { 'Content-Type': 'application/octet-stream' }, body: '',
    bodySerializer: () => file ?? new Blob(),
  });
  if (data && 'observations' in data) return data;
  return fail(error, 'Could not test this connector.');
}

export async function testCustomMcp(persona: string, connector: MCPConnector) {
  const { data, error } = await api.POST('/api/connectors/{source_id}/test', {
    params: { path: { source_id: connector.id },
      query: { demo_persona_id: persona, config_revision: connector.configuration_revision } },
  });
  if (data && 'capabilities' in data) return data;
  return fail(error, 'Could not test this Streamable HTTP connection.');
}

export async function testSupabase(persona: string, connector: SupabaseConnector) {
  const { data, error } = await api.POST('/api/connectors/{source_id}/test', {
    params: { path: { source_id: connector.id },
      query: { demo_persona_id: persona, config_revision: connector.configuration_revision } },
  });
  if (data && 'tables' in data) return data;
  return fail(error, 'Could not test this Supabase project.');
}

export async function testRemoteMcp(persona: string, connector: RemoteMCPConnector) {
  const { data, error } = await api.POST('/api/connectors/{source_id}/test', {
    params: { path: { source_id: connector.id },
      query: { demo_persona_id: persona, config_revision: connector.configuration_revision } },
  });
  if (data && 'tools' in data) return data;
  return fail(error, 'Could not test this MCP server.');
}

/** Ask the backend for this source's Supabase sign-in page. The browser signs in there, not here. */
export async function startSupabaseSignIn(persona: string, connector: SupabaseConnector) {
  const { data, error } = await api.POST('/api/connectors/{source_id}/sign-in', {
    params: { path: { source_id: connector.id }, query: { demo_persona_id: persona } },
  });
  return data?.authorization_url ?? fail(error, 'Could not start Sign in with Supabase.');
}

/** The signed-in account's projects. The backend reads them with the stored sign-in. */
export async function listSupabaseProjects(persona: string, source_id: string, signal?: AbortSignal) {
  const { data, error } = await api.GET('/api/connectors/{source_id}/projects', {
    params: { path: { source_id }, query: { demo_persona_id: persona } }, signal, cache: 'no-store',
  });
  return data ?? fail(error, 'Could not list your Supabase projects.');
}

export async function removeConnector(persona: string,
  connector: SnapshotConnector | InspectionImportConnector | MCPConnector | SupabaseConnector | RemoteMCPConnector) {
  const { response, error } = await api.DELETE('/api/connectors/{source_id}', {
    params: { path: { source_id: connector.id }, query: { demo_persona_id: persona, revision: connector.revision } },
  });
  if (!response.ok) fail(error, 'Could not remove this connector.');
}

export function snapshotEvidenceUrl(persona: string, id: string) {
  const route = '/api/evidence/{artifact_id}/content' satisfies keyof paths;
  return `${route.replace('{artifact_id}', encodeURIComponent(id))}?${new URLSearchParams({ demo_persona_id: persona })}`;
}


export async function testInspectionMedia(persona: string, connector: InspectionImportConnector, files: File[]) {
  const fragments = files.flatMap((file) => {
    const bytes = new ArrayBuffer(4);
    new DataView(bytes).setUint32(0, file.size);
    return [bytes, file];
  });
  const { data, error } = await api.POST('/api/connectors/{source_id}/test', {
    params: { path: { source_id: connector.id },
      query: { demo_persona_id: persona, config_revision: connector.configuration_revision } },
    headers: { 'Content-Type': 'application/octet-stream' }, body: '',
    bodySerializer: () => new Blob(fragments),
  });
  if (data && 'capture' in data) return data;
  return fail(error, 'Could not test this inspection upload.');
}

export async function loadInspectionImports(persona: string, asset_id: string, signal: AbortSignal) {
  const { data, error } = await api.GET('/api/inspection-media/imports', {
    params: { query: { demo_persona_id: persona, asset_id } }, signal, cache: 'no-store',
  });
  return data ?? fail(error, 'Could not load inspection snapshots.');
}

export function setupPreviewUrl(persona: string, source: InspectionImportConnector, id: string) {
  const query = new URLSearchParams({ demo_persona_id: persona, revision: String(source.revision) });
  return `/api/connectors/${source.id}/preview/${id}?${query}`;
}
