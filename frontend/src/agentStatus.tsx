import { createContext, useContext, useEffect, useState } from 'react';
import type { AgentID, VsfEvent } from './api';
import type { PlatformStream } from './useWorkspaceEvents';
import './platform-status.css';

/** What a role's runtime last published with POST /agents/{role}/status (manual A46). */
export type AgentActivity = 'idle' | 'thinking' | 'walking' | 'waiting';

export type AgentStatus = { activity: AgentActivity; incidentId: string | null; time: string };

/**
 * Agent status on the platform: the latest agent.status per agent, and whether the platform is
 * ready. Undefined on the legacy simulator, where avatars and profiles show no platform status.
 */
export type AgentStatusBoard = { statuses: Partial<Record<AgentID, AgentStatus>>; platformReady: boolean };

const roles: Record<string, AgentID> = { pe: 'platform_engineer', ops: 'field_ops_manager', mgr: 'farm_manager' };
const activities = new Set<string>(['idle', 'thinking', 'walking', 'waiting']);

/** What the UI shows: a published activity, paused (platform not ready) or unknown (nothing published yet). */
export type ShownActivity = AgentActivity | 'paused' | 'unknown';

export const activityLabels: Record<ShownActivity, string> = {
  idle: 'Idle', thinking: 'Thinking', walking: 'In the field', waiting: 'Waiting', paused: 'Paused',
  unknown: 'No status published yet',
};

/** The agent.status events of the platform stream, latest per agent. The stream replays from seq 0 on load. */
export function useAgentStatuses(stream: PlatformStream) {
  const [statuses, setStatuses] = useState<Partial<Record<AgentID, AgentStatus>>>({});
  const { subscribe } = stream;
  useEffect(() => subscribe((event: VsfEvent) => {
    if (event.type !== 'agent.status') return;
    const agent = roles[String(event.data.agent)];
    const activity = String(event.data.status);
    if (!agent || !activities.has(activity)) return;
    setStatuses((current) => ({
      ...current, [agent]: { activity: activity as AgentActivity, incidentId: event.incident_id, time: event.time },
    }));
  }), [subscribe]);
  return statuses;
}

export const AgentStatusContext = createContext<AgentStatusBoard | undefined>(undefined);

/**
 * What to show for one agent on the platform: paused whenever the platform is not ready (runtimes do
 * not run then, whatever they last published), otherwise its last published status, or unknown before
 * any. Undefined off the platform.
 */
export function useAgentStatus(role: AgentID | undefined): { activity: ShownActivity; incidentId: string | null; time?: string } | undefined {
  const board = useContext(AgentStatusContext);
  if (!board || !role) return undefined;
  const status = board.statuses[role];
  if (!board.platformReady) return { activity: 'paused', incidentId: null, time: status?.time };
  return status ?? { activity: 'unknown', incidentId: null };
}

/** The status word beside an agent's name in the sidebar: only when it is doing something or paused. */
export function AgentActivityTag({ role }: { role: AgentID | undefined }) {
  const status = useAgentStatus(role);
  if (!status || status.activity === 'idle' || status.activity === 'unknown') return null;
  return <span className="agent-activity-tag" data-activity={status.activity}>{activityLabels[status.activity]}</span>;
}
