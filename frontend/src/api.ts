import createClient from 'openapi-fetch';
import type { components, paths } from './api.generated';

export type Asset = components['schemas']['Asset'];
export type Bootstrap = components['schemas']['Bootstrap'];
export type FarmSnapshot = components['schemas']['FarmSnapshot'];
export type Observation = components['schemas']['Observation'];
export type FarmEvent = components['schemas']['FarmEvent'];
export type FieldOpsRun = components['schemas']['FieldOpsRun'];
export type CaptureFieldOpsRun = components['schemas']['CaptureFieldOpsRun'];
export type InspectionRun = FieldOpsRun | CaptureFieldOpsRun;
export type CaptureMetadata = components['schemas']['CaptureMetadata'];
export type Fixture = components['schemas']['Fixture'];
export type ReplayClock = components['schemas']['ReplayClock'];
export type ReplayRecovery = components['schemas']['ReplayRecovery'];
export type ReplaySkip = components['schemas']['ReplaySkip'];
export type ReplayMode = NonNullable<ReplayClock['mode']>;
export type ReplayAction = paths['/api/scenarios/{scenario_id}/{action}']['post']['parameters']['path']['action'];
export type ObservationFrame = components['schemas']['ObservationFrame'];
export type OperationsGroup = components['schemas']['OperationsGroup'];
export type ChatTurn = components['schemas']['ChatTurn'];
export type ChatMessage = components['schemas']['ChatMessage'];
export type ChatCommand = components['schemas']['MessageCommand'];
export type ChatEvent = components['schemas']['ChatEvent'];
export type OperationalFact = components['schemas']['OperationalFact'];
export type AgentID = NonNullable<ChatCommand['mentions']>[number];
export type AgentProfile = components['schemas']['AgentProfile'];
export type AgentSettings = components['schemas']['AgentSettings'];
export type SettingsEdit = components['schemas']['SettingsEdit'];

const api = createClient<paths>();

export async function loadAgentSettings(persona: string, role_id: AgentID, signal: AbortSignal) {
  const { data } = await api.GET('/api/agents/{role_id}/settings', {
    params: { path: { role_id }, query: { demo_persona_id: persona } }, signal, cache: 'no-store',
  });
  if (!data) throw new Error('Could not load agent settings.');
  return data;
}

export async function saveAgentSettings(persona: string, role_id: AgentID, body: SettingsEdit) {
  const { data, error } = await api.PATCH('/api/agents/{role_id}/settings', {
    params: { path: { role_id }, query: { demo_persona_id: persona } }, body,
  });
  if (!data) throw new Error(typeof error?.detail === 'string' ? error.detail : 'Could not save agent settings.');
  return data;
}

export async function loadAgentProfile(persona: string, role_id: AgentID, conversation_id: string,
  case_id: string | undefined, asset_id: string, signal: AbortSignal) {
  const { data, error } = await api.GET('/api/agents/{role_id}/profile', {
    params: { path: { role_id }, query: { demo_persona_id: persona, conversation_id, case_id, asset_id } },
    cache: 'no-store', signal,
  });
  if (!data) throw new Error(typeof error?.detail === 'string' ? error.detail : 'Could not load the agent profile.');
  return data;
}

export async function loadPrivateEvidence(persona: string, artifact_id: string, signal: AbortSignal) {
  const { data } = await api.GET('/api/evidence/{artifact_id}/content', {
    params: { path: { artifact_id }, query: { demo_persona_id: persona } },
    parseAs: 'text', signal, cache: 'no-store',
  });
  if (data === undefined) throw new Error('Private evidence is unavailable.');
  return data;
}

export async function loadConversation(persona: string, conversation_id: string, options?: {
  signal?: AbortSignal;
  before?: string;
  messageIds?: string[];
}) {
  const { data, error } = await api.GET('/api/conversations/{conversation_id}/messages', {
    params: { path: { conversation_id }, query: {
      demo_persona_id: persona, before_message_id: options?.before, message_ids: options?.messageIds,
    } },
    signal: options?.signal, cache: 'no-store',
  });
  if (!data) throw new Error(typeof error?.detail === 'string' ? error.detail : 'Could not load the conversation.');
  return data;
}

export async function sendMessage(persona: string, conversation_id: string, body: ChatCommand) {
  const { data, error } = await api.POST('/api/conversations/{conversation_id}/messages', {
    params: { path: { conversation_id }, query: { demo_persona_id: persona } }, body,
  });
  if (!data) throw new Error(apiProblem(error?.detail, 'Could not confirm this message.'));
  return data;
}

export async function stopReply(persona: string, conversation_id: string, task_id: string) {
  const { data, error } = await api.POST('/api/conversations/{conversation_id}/tasks/{task_id}/stop', {
    params: { path: { conversation_id, task_id }, query: { demo_persona_id: persona } },
  });
  if (!data) throw new Error(typeof error?.detail === 'string' ? error.detail : 'Could not stop this reply.');
  return data;
}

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

export async function loadFieldOps(persona: string, signal: AbortSignal, showFixture: boolean) {
  const options = { params: { query: { demo_persona_id: persona } }, signal, cache: 'no-store' } as const;
  const [fixtures, latest] = await Promise.all([
    showFixture ? api.GET('/api/field-ops/fixtures', options) : undefined,
    api.GET('/api/field-ops/runs/latest', options),
  ]);
  if ((showFixture && !fixtures?.data) || !latest.response.ok) throw new Error('Could not load Field Ops.');
  return { fixtures: fixtures?.data ?? [], latest: latest.data ?? undefined };
}

export function frameUrl(persona: string, frameId: string) {
  const path = '/api/field-ops/frames/{frame_id}' satisfies keyof paths;
  return `${path.replace('{frame_id}', encodeURIComponent(frameId))}?${new URLSearchParams({ demo_persona_id: persona })}`;
}

export async function startFieldOps(persona: string, selection: { fixture_id: Fixture['id'] } | { capture_id: string }) {
  const { data, error } = await api.POST('/api/field-ops/runs', {
    params: { query: { demo_persona_id: persona } }, body: selection,
  });
  if (!data) throw new Error(typeof error?.detail === 'string' ? error.detail : 'Could not start the inspection.');
  return data;
}

export const capturePageSize = 30;

export async function loadCaptures(persona: string, signal?: AbortSignal, offset = 0) {
  const { data } = await api.GET('/api/inspection-media/captures', {
    params: { query: { demo_persona_id: persona, limit: capturePageSize, offset } }, cache: 'no-store', signal,
  });
  if (!data) throw new Error('Could not load inspection captures.');
  return data;
}

export async function loadCapture(persona: string, captureId: string, signal: AbortSignal) {
  const { data } = await api.GET('/api/inspection-media/captures/{capture_id}', {
    params: { path: { capture_id: captureId }, query: { demo_persona_id: persona } }, cache: 'no-store', signal,
  });
  if (!data) throw new Error('Could not load the active inspection capture.');
  return data;
}

export async function captureString(persona: string, asset: string, clock: ReplayClock) {
  const { data, error } = await api.POST('/api/inspection-media/captures', {
    params: { query: { demo_persona_id: persona } },
    body: { asset_id: asset, simulation_run_id: clock.run_id, context_epoch: clock.context_epoch },
  });
  if (!data) throw new Error(typeof error?.detail === 'string' ? error.detail : 'Could not capture inspection media.');
  return data;
}

export function captureFrameUrl(persona: string, captureId: string, frameId: string) {
  const path = '/api/inspection-media/captures/{capture_id}/frames/{frame_id}' satisfies keyof paths;
  return `${path.replace('{capture_id}', encodeURIComponent(captureId)).replace('{frame_id}', encodeURIComponent(frameId))}?${new URLSearchParams({ demo_persona_id: persona })}`;
}

export async function stopFieldOps(persona: string, runId: string) {
  const { data } = await api.POST('/api/field-ops/runs/{run_id}/stop', {
    params: { path: { run_id: runId }, query: { demo_persona_id: persona } },
  });
  if (!data) throw new Error('Could not stop the inspection.');
  return data;
}

export async function commandReplay(persona: string, clock: ReplayClock, action: ReplayAction) {
  const { data, error, response } = await api.POST('/api/scenarios/{scenario_id}/{action}', {
    params: { path: { scenario_id: clock.scenario_id, action }, query: { demo_persona_id: persona } },
    body: { run_id: clock.run_id, version: clock.version },
  });
  if (!data) throw new Error(typeof error?.detail === 'string' ? error.detail : response.status === 409
    ? 'The replay changed. Review the current state before trying again.'
    : 'Could not change the replay state.');
  return data;
}

export async function loadReplayRecovery(persona: string, scenario: ReplayClock['scenario_id'], signal: AbortSignal) {
  const { data, error } = await api.GET('/api/scenarios/{scenario_id}/recovery', {
    params: { path: { scenario_id: scenario }, query: { demo_persona_id: persona } },
    signal, cache: 'no-store',
  });
  if (!data) throw new Error(typeof error?.detail === 'string' ? error.detail : 'Could not load retained work.');
  return data;
}

export async function changeReplayMode(persona: string, clock: ReplayClock, mode: ReplayMode) {
  const { data, error } = await api.PUT('/api/scenarios/{scenario_id}/mode', {
    params: { path: { scenario_id: clock.scenario_id }, query: { demo_persona_id: persona } },
    body: { run_id: clock.run_id, version: clock.version, mode },
  });
  if (!data) throw new Error(typeof error?.detail === 'string' ? error.detail : 'Could not change the clock mode.');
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

export type CaseQueueData = components['schemas']['CaseQueue'];
export type CaseSummary = components['schemas']['CaseSummary'];
export type CaseDetail = components['schemas']['CaseDetail'];
export type CaseControl = components['schemas']['CaseControl'];
type CaseVersion = Omit<CaseControl, 'command_id'>;
export type OperatorChoice = components['schemas']['OperatorChoice'];
export type CapIncrease = components['schemas']['CapIncrease'];
export type ManagerDecision = components['schemas']['ManagerDecision'];
export type CaseEvidence = components['schemas']['CaseEvidence'];
export type CaseTask = components['schemas']['CaseTask'];
export type InspectionCase = components['schemas']['InspectionCaseView'];
export type InspectionJob = components['schemas']['InspectionJob'];
export type InspectionDemoRequest = components['schemas']['DemoInspectionRequest'];

function apiProblem(detail: unknown, fallback: string) {
  if (typeof detail === 'string') return detail;
  if (detail && typeof detail === 'object' && 'message' in detail && typeof detail.message === 'string') {
    return detail.message;
  }
  return fallback;
}

export function caseVersion(detail: CaseSummary, clock: ReplayClock): CaseVersion {
  return { run_id: clock.run_id, replay_version: clock.version, case_revision: detail.revision ?? 1,
    steering_revision: detail.steering_revision ?? 0 };
}

export async function changeCaseControl(
  persona: string, case_id: string, command: CaseControl,
  operation: 'stop' | 'resume' | { decision: OperatorChoice } | { cap: CapIncrease },
) {
  const params = { path: { case_id }, query: { demo_persona_id: persona } };
  const { data, error } = typeof operation === 'string'
    ? await api.POST(operation === 'stop' ? '/api/cases/{case_id}/stop' : '/api/cases/{case_id}/resume',
        { params, body: command })
    : 'decision' in operation
      ? await api.POST('/api/cases/{case_id}/operator-decisions', { params, body: operation.decision })
      : await api.POST('/api/cases/{case_id}/cap', { params, body: operation.cap });
  if (!data) throw new Error(apiProblem(error?.detail, 'Could not confirm this case control.'));
  return data;
}

export async function loadCaseQueue(persona: string, signal: AbortSignal) {
  const { data } = await api.GET('/api/cases', {
    params: { query: { demo_persona_id: persona } }, signal, cache: 'no-store',
  });
  if (!data) throw new Error('Could not load the case queue.');
  return data;
}

export async function loadCase(persona: string, caseId: string, signal: AbortSignal) {
  const { data } = await api.GET('/api/cases/{case_id}', {
    params: { path: { case_id: caseId }, query: { demo_persona_id: persona } }, signal, cache: 'no-store',
  });
  if (!data) throw new Error('Could not load case evidence.');
  return data;
}

export async function loadInspections(persona: string, caseId: string, signal: AbortSignal) {
  const { data, error } = await api.GET('/api/cases/{case_id}/inspections', {
    params: { path: { case_id: caseId }, query: { demo_persona_id: persona } }, cache: 'no-store', signal,
  });
  if (!data) throw new Error(typeof error?.detail === 'string' ? error.detail : 'Could not load assigned inspections.');
  return data;
}

export async function queueInspection(persona: string, caseId: string, body: InspectionDemoRequest) {
  const { data, error } = await api.POST('/api/cases/{case_id}/inspections/demo-assignments', {
    params: { path: { case_id: caseId }, query: { demo_persona_id: persona } }, body,
  });
  if (!data) throw new Error(typeof error?.detail === 'string' ? error.detail : 'Could not confirm the demo assignment.');
  return data;
}

export async function stopInspection(persona: string, task: CaseTask, replay: ReplayClock) {
  const { response, error } = await api.POST('/api/cases/{case_id}/inspections/{assignment_id}/stop', {
    params: { path: { case_id: task.case_id, assignment_id: task.causation_id }, query: { demo_persona_id: persona } },
    body: { run_id: task.run_id, replay_version: replay.version },
  });
  if (!response.ok) throw new Error(typeof error?.detail === 'string' ? error.detail : 'Could not stop inspection work.');
}

export async function resumeInspection(persona: string, caseId: string, replay: ReplayClock, stopGeneration: string) {
  const { response, error } = await api.POST('/api/cases/{case_id}/inspections/resume', {
    params: { path: { case_id: caseId }, query: { demo_persona_id: persona } },
    body: { run_id: replay.run_id, replay_version: replay.version, stop_generation: stopGeneration },
  });
  if (!response.ok) throw new Error(typeof error?.detail === 'string' ? error.detail : 'Could not resume inspection work.');
}

export async function stopDiagnosis(persona: string, task: CaseTask) {
  const { data, error } = await api.POST('/api/cases/{case_id}/diagnostic/stop', {
    params: { path: { case_id: task.case_id }, query: { demo_persona_id: persona } },
    body: { run_id: task.run_id, task_id: task.id },
  });
  if (!data) throw new Error(typeof error?.detail === 'string' ? error.detail : 'Could not stop Platform diagnosis.');
  return data;
}

export async function stopManagerDecision(persona: string, task: CaseTask) {
  const { data, error } = await api.POST('/api/cases/{case_id}/decisions/stop', {
    params: { path: { case_id: task.case_id }, query: { demo_persona_id: persona } },
    body: { run_id: task.run_id, task_id: task.id },
  });
  if (!data) throw new Error(typeof error?.detail === 'string' ? error.detail : 'Could not stop the Manager decision.');
}

export async function resumeManagerDecision(persona: string, detail: CaseDetail, replay: ReplayClock, stopGeneration: string) {
  const { response, error } = await api.POST('/api/cases/{case_id}/decisions/resume', {
    params: { path: { case_id: detail.id }, query: { demo_persona_id: persona } },
    body: { run_id: replay.run_id, replay_version: replay.version, stop_generation: stopGeneration },
  });
  if (!response.ok) throw new Error(typeof error?.detail === 'string' ? error.detail : 'Could not resume the Manager decision.');
}

export async function requestManagerDecision(persona: string, detail: CaseDetail, replay: ReplayClock, commandId: string) {
  const { data, error } = await api.POST('/api/cases/{case_id}/decisions', {
    params: { path: { case_id: detail.id }, query: { demo_persona_id: persona } },
    body: { command_id: commandId, run_id: replay.run_id, replay_version: replay.version, case_revision: detail.revision ?? 1 },
  });
  if (!data) throw new Error(typeof error?.detail === 'string' ? error.detail : 'Could not request a Manager decision.');
}

export async function investigateProductionDrop(
  persona: string, clock: ReplayClock, episodeId: string, commandId: string,
) {
  const { data, response } = await api.POST('/api/cases/weather/{episode_id}/investigations', {
    params: { path: { episode_id: episodeId }, query: { demo_persona_id: persona } },
    body: { run_id: clock.run_id, version: clock.version, command_id: commandId },
  });
  if (!data) throw new Error(response.status === 409
    ? 'The replay changed. Review the production drop before trying again.'
    : 'Could not confirm the investigation request. Try again to check its status.');
  return data;
}

export type PortfolioView = components['schemas']['PortfolioView'];
export type PortfolioCommand = components['schemas']['PortfolioCommand'];
export type ScheduleCommand = components['schemas']['ScheduleCommand'];
export type RankedOption = components['schemas']['RankedOption'];

export async function loadPortfolio(persona: string, signal: AbortSignal) {
  const { data, error } = await api.GET('/api/portfolio', {
    params: { query: { demo_persona_id: persona } }, signal, cache: 'no-store',
  });
  if (!data) throw new Error(typeof error?.detail === 'string' ? error.detail : 'Could not load the portfolio.');
  return data;
}

export async function requestPortfolioRecord(persona: string, action: 'reports' | 'priorities', body: PortfolioCommand) {
  const { data, error } = await api.POST(action === 'reports' ? '/api/portfolio/reports' : '/api/portfolio/priorities', {
    params: { query: { demo_persona_id: persona } }, body,
  });
  if (!data) throw new Error(typeof error?.detail === 'string' ? error.detail : 'Could not confirm the portfolio request.');
  return data;
}

export async function reorderPortfolioResource(persona: string, body: ScheduleCommand) {
  const { data, error } = await api.POST('/api/portfolio/schedule', {
    params: { query: { demo_persona_id: persona } }, body,
  });
  if (!data) throw new Error(typeof error?.detail === 'string' ? error.detail : 'Could not confirm the schedule change.');
  return data;
}

// The Solar-Farm platform, read through the same-origin gateway /api/vsf/* (README §3.6).
// Replies are the platform envelope {ok, summary, as_of, data}; null in data means unknown, never 0.

export type VsfStatus = components['schemas']['VsfStatus'];
export type VsfPlayback = components['schemas']['VsfPlayback'];
export type VsfPlant = components['schemas']['VsfPlant'];
export type VsfPlantStatus = components['schemas']['VsfPlantStatus'];
export type VsfDevice = components['schemas']['VsfDevice'];
export type VsfDeviceMeta = components['schemas']['VsfDeviceMeta'];
export type VsfInverterRealtime = components['schemas']['VsfInverterRealtime'];
export type VsfStringReading = components['schemas']['VsfStringReading'];
export type VsfClockInput = components['schemas']['VsfClockInput'];
export type VsfHealth = components['schemas']['VsfHealth'];
export type VsfIncident = components['schemas']['VsfIncident'];
export type VsfIncidentDetail = components['schemas']['VsfIncidentDetail'];
export type VsfTimelineEntry = components['schemas']['VsfTimelineEntry'];
export type VsfAnomaly = components['schemas']['VsfAnomaly'];
export type VsfTask = components['schemas']['VsfTask'];
export type VsfCommand = components['schemas']['VsfCommand'];
export type VsfApproval = components['schemas']['VsfApproval'];
export type VsfVendorTicket = components['schemas']['VsfVendorTicket'];
export type VsfIsolation = components['schemas']['VsfIsolation'];
export type VsfDecisionInput = components['schemas']['VsfApprovalDecisionInput'];

/** A platform reply: the summary and as-of time travel with the data. */
export type VsfEnvelope<T> = { ok: true; summary: string; as_of: string | null; data: T };

/** One frame of /api/vsf/events, relayed unchanged from the platform (`id: seq`, `event: type`). */
export type VsfEvent = {
  seq: number;
  type: string;
  time: string;
  plant_id: string | null;
  incident_id: string | null;
  data: Record<string, unknown>;
};

/** Every event type the pinned platform emits; EventSource only delivers types it listens for. */
export const vsfEventTypes = [
  'agent.status', 'alarm.cleared', 'alarm.raised', 'anomaly.detected', 'anomaly.recovery_progress',
  'approval.decided', 'approval.requested', 'command.applied', 'command.failed', 'command.verified', 'handoff',
  'incident.created', 'incident.stale', 'incident.step', 'incident.updated', 'isolation.decided', 'isolation.expired',
  'isolation.requested', 'module.replacement_completed', 'optimizer.daily_review', 'report.submitted',
  'routine.daily', 'routine.hourly', 'routine.startup', 'routine.weekly', 'string.status_changed',
  'task.completed', 'task.failed', 'task.started', 'task.waiting', 'telemetry.tick',
  'vendor_ticket.closed', 'vendor_ticket.created', 'vendor_ticket.reply', 'vendor_ticket.visit',
] as const;

/** A refused or failed platform call, with the platform's error code and hint when it sent them. */
export class VsfError extends Error {
  constructor(message: string, readonly code: string, readonly status: number, readonly hint?: string | null) {
    super(message);
    this.name = 'VsfError';
  }
}

function vsfError(error: unknown, status: number, fallback: string) {
  if (error && typeof error === 'object') {
    // The gateway and the platform answer {ok: false, error: {code, message, hint}}.
    const problem = 'error' in error ? error.error : undefined;
    if (problem && typeof problem === 'object' && 'message' in problem && typeof problem.message === 'string') {
      const code = 'code' in problem && typeof problem.code === 'string' ? problem.code : 'unknown';
      const hint = 'hint' in problem && typeof problem.hint === 'string' ? problem.hint : undefined;
      return new VsfError(problem.message, code, status, hint);
    }
    // An unknown demo persona is refused by the app itself, as {detail}.
    if ('detail' in error && typeof error.detail === 'string') return new VsfError(error.detail, 'not_allowed', status);
  }
  return new VsfError(fallback, status === 503 ? 'upstream_unavailable' : 'unknown', status);
}

async function vsfReply<T>(
  request: Promise<{ data?: { ok: true; summary: string; as_of: string | null; data: T }; error?: unknown; response: Response }>,
  fallback: string,
): Promise<VsfEnvelope<T>> {
  let result: Awaited<typeof request>;
  try {
    result = await request;
  } catch (reason) {
    if (reason instanceof DOMException && reason.name === 'AbortError') throw reason;
    throw new VsfError(fallback, 'network', 0);
  }
  const { data, error, response } = result;
  if (data?.ok) return data;
  throw vsfError(error, response.status, fallback);
}

const DEVICE_PAGE = 50; // the gateway's and the platform's page limit

/** The typed client over /api/vsf/*. Every call takes the demo persona; the token stays on the server. */
export const vsf = {
  /** Whether this server runs on the platform: disabled means the legacy simulator owns the farm. */
  async status(persona: string, signal?: AbortSignal): Promise<VsfStatus> {
    const { data, error, response } = await api.GET('/api/vsf/status', {
      params: { query: { demo_persona_id: persona } }, signal, cache: 'no-store',
    });
    if (!data) throw vsfError(error, response.status, 'Could not read the platform status.');
    return data;
  },

  /** The platform's own /health: readiness and the playback clock (time, paused, speed, data end). Not enveloped. */
  async health(persona: string, signal?: AbortSignal): Promise<VsfHealth> {
    let result;
    try {
      result = await api.GET('/api/vsf/health', { params: { query: { demo_persona_id: persona } }, signal, cache: 'no-store' });
    } catch (reason) {
      if (reason instanceof DOMException && reason.name === 'AbortError') throw reason;
      throw new VsfError('Could not read the platform clock.', 'network', 0);
    }
    const { data, error, response } = result;
    if (data) return data;
    throw vsfError(error, response.status, 'Could not read the platform clock.');
  },

  plant(persona: string, plant_id: string, signal?: AbortSignal) {
    return vsfReply(api.GET('/api/vsf/plants/{plant_id}', {
      params: { path: { plant_id }, query: { demo_persona_id: persona } }, signal, cache: 'no-store',
    }), 'Could not load the plant.');
  },

  plantRealtime(persona: string, plant_id: string, signal?: AbortSignal) {
    return vsfReply(api.GET('/api/vsf/plants/{plant_id}/realtime', {
      params: { path: { plant_id }, query: { demo_persona_id: persona } }, signal, cache: 'no-store',
    }), 'Could not load the plant status.');
  },

  /** Every device matching the filter, following the platform's cursor across pages. */
  async devices(persona: string, plant_id: string, filter: { type?: string; state?: string }, signal?: AbortSignal) {
    const items: VsfDevice[] = [];
    let cursor: string | undefined;
    let as_of: string | null = null;
    do {
      const page = await vsfReply(api.GET('/api/vsf/plants/{plant_id}/devices', {
        params: { path: { plant_id }, query: { demo_persona_id: persona, ...filter, limit: DEVICE_PAGE, cursor } },
        signal, cache: 'no-store',
      }), 'Could not load the device list.');
      items.push(...page.data.items);
      as_of = page.as_of;
      cursor = page.data.next_cursor ?? undefined;
    } while (cursor);
    return { items, as_of };
  },

  device(persona: string, device_id: string, signal?: AbortSignal) {
    return vsfReply(api.GET('/api/vsf/devices/{device_id}', {
      params: { path: { device_id }, query: { demo_persona_id: persona } }, signal, cache: 'no-store',
    }), 'Could not load the device.');
  },

  /** Realtime readings of the devices that report; a device without a row has no observed data. */
  inverterRealtime(persona: string, plant_id: string, signal?: AbortSignal) {
    return vsfReply(api.GET('/api/vsf/plants/{plant_id}/devices/realtime', {
      params: { path: { plant_id }, query: { demo_persona_id: persona, type: 'inverter' } }, signal, cache: 'no-store',
    }), 'Could not load inverter readings.');
  },

  strings(persona: string, device_id: string, signal?: AbortSignal) {
    return vsfReply(api.GET('/api/vsf/devices/{device_id}/strings', {
      params: { path: { device_id }, query: { demo_persona_id: persona } }, signal, cache: 'no-store',
    }), 'Could not load the strings.');
  },

  /** Operator only: pause, resume, change speed or move the platform clock forward. */
  clock(persona: string, body: VsfClockInput) {
    return vsfReply(api.POST('/api/vsf/admin/clock', {
      params: { query: { demo_persona_id: persona } }, body,
    }), 'Could not change the platform clock.');
  },

  /** One page of incidents (the platform lists every status unless filtered). */
  incidents(persona: string, filter: { status?: string; assignee?: string; cursor?: string } = {}, signal?: AbortSignal) {
    return vsfReply(api.GET('/api/vsf/incidents', {
      params: { query: { demo_persona_id: persona, limit: 50, ...filter } }, signal, cache: 'no-store',
    }), 'Could not load the incidents.');
  },

  /**
   * One incident with its linked IDs and the latest 50 timeline entries. The platform records this
   * read on the incident's timeline, so call it on events, never on a timer.
   */
  incident(persona: string, incident_id: string, signal?: AbortSignal) {
    return vsfReply(api.GET('/api/vsf/incidents/{incident_id}', {
      params: { path: { incident_id }, query: { demo_persona_id: persona } }, signal, cache: 'no-store',
    }), `Could not load incident ${incident_id}.`);
  },

  anomalies(persona: string, plant_id: string, signal?: AbortSignal) {
    return vsfReply(api.GET('/api/vsf/analytics/anomalies', {
      params: { query: { demo_persona_id: persona, plant_id, limit: 50 } }, signal, cache: 'no-store',
    }), 'Could not load the anomalies.');
  },

  task(persona: string, task_id: string, signal?: AbortSignal) {
    return vsfReply(api.GET('/api/vsf/tasks/{task_id}', {
      params: { path: { task_id }, query: { demo_persona_id: persona } }, signal, cache: 'no-store',
    }), `Could not load task ${task_id}.`);
  },

  command(persona: string, command_id: string, signal?: AbortSignal) {
    return vsfReply(api.GET('/api/vsf/commands/{command_id}', {
      params: { path: { command_id }, query: { demo_persona_id: persona } }, signal, cache: 'no-store',
    }), `Could not load command ${command_id}.`);
  },

  /** Approvals in one status; the platform's default is pending. */
  approvals(persona: string, status?: 'pending' | 'approved' | 'rejected' | 'expired', signal?: AbortSignal) {
    return vsfReply(api.GET('/api/vsf/approvals', {
      params: { query: { demo_persona_id: persona, status, limit: 50 } }, signal, cache: 'no-store',
    }), 'Could not load the approvals.');
  },

  approval(persona: string, approval_id: string, signal?: AbortSignal) {
    return vsfReply(api.GET('/api/vsf/approvals/{approval_id}', {
      params: { path: { approval_id }, query: { demo_persona_id: persona } }, signal, cache: 'no-store',
    }), `Could not load approval ${approval_id}.`);
  },

  vendorTicket(persona: string, ticket_id: string, signal?: AbortSignal) {
    return vsfReply(api.GET('/api/vsf/vendor-tickets/{ticket_id}', {
      params: { path: { ticket_id }, query: { demo_persona_id: persona } }, signal, cache: 'no-store',
    }), `Could not load vendor ticket ${ticket_id}.`);
  },

  isolation(persona: string, isolation_id: string, signal?: AbortSignal) {
    return vsfReply(api.GET('/api/vsf/isolations/{isolation_id}', {
      params: { path: { isolation_id }, query: { demo_persona_id: persona } }, signal, cache: 'no-store',
    }), `Could not load isolation ${isolation_id}.`);
  },

  /** Operator only: approve or reject a human-routed approval. */
  decideApproval(persona: string, approval_id: string, body: VsfDecisionInput) {
    return vsfReply(api.POST('/api/vsf/approvals/{approval_id}/decision', {
      params: { path: { approval_id }, query: { demo_persona_id: persona } }, body,
    }), `Could not record the decision on ${approval_id}.`);
  },

  /** The platform's event stream. The browser's EventSource resumes from Last-Event-ID by itself. */
  events(persona: string, since?: number) {
    const path = '/api/vsf/events' satisfies keyof paths;
    const params = new URLSearchParams({ demo_persona_id: persona });
    if (since !== undefined) params.set('since', String(since));
    return new EventSource(`${path}?${params}`);
  },
};
