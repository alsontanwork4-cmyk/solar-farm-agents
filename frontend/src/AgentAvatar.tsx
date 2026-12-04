import type { AgentID } from './api';
import { useAgentStatus } from './agentStatus';

/**
 * Small, distinct teammates. Labels live on the adjacent controls. With `showStatus`, on the platform
 * a dot marks the agent's last published agent.status (or paused while the platform is unavailable);
 * the status word itself sits beside the avatar.
 */
export function AgentAvatar({ role = 'farm_manager', size = 32, showStatus = false }: {
  role?: AgentID;
  size?: number;
  showStatus?: boolean;
}) {
  const status = useAgentStatus(showStatus ? role : undefined);
  const avatar = <AgentFace role={role} size={size} />;
  if (!status || status.activity === 'unknown') return avatar;
  return <span className="agent-avatar-status" data-activity={status.activity}>
    {avatar}<span className="agent-status-dot" aria-hidden="true" />
  </span>;
}

function AgentFace({ role, size }: { role: AgentID; size: number }) {
  const engineer = role === 'platform_engineer';
  const field = role === 'field_ops_manager';
  const color = engineer ? '#7171a2' : field ? '#568774' : '#ab8549';
  const background = engineer ? '#eeedf9' : field ? '#e9f3ed' : '#faf0db';
  return <svg className="agent-avatar" aria-hidden="true" width={size} height={size} viewBox="0 0 48 48" fill="none">
    <rect x="1" y="1" width="46" height="46" rx="15" fill={background} />
    {!field && <path d="M24 11V7M12 13l-2-2M36 13l2-2" stroke={color} strokeWidth="2" strokeLinecap="round" />}
    <rect x="10" y="14" width="28" height="25" rx="10" fill="white" stroke={color} strokeWidth="1.6" />
    {field && <><path d="M11 20a13 13 0 0 1 26 0" fill="#efcf78" stroke={color} strokeWidth="1.6" />
      <path d="M9 20h30M22 9v8M26 9v8" stroke={color} strokeWidth="1.6" strokeLinecap="round" /></>}
    {engineer && <><rect x="13" y="21" width="9" height="8" rx="3" stroke={color} strokeWidth="1.6" />
      <rect x="26" y="21" width="9" height="8" rx="3" stroke={color} strokeWidth="1.6" /><path d="M22 24h4" stroke={color} strokeWidth="1.6" /></>}
    <circle cx="18" cy="25" r="1.8" fill={color} /><circle cx="30" cy="25" r="1.8" fill={color} />
    <path d="M21 32q3 3 6 0" stroke={color} strokeWidth="1.8" strokeLinecap="round" />
    {!engineer && <><ellipse cx="14.5" cy="29.5" rx="2" ry="1.3" fill="#ebc0a7" /><ellipse cx="33.5" cy="29.5" rx="2" ry="1.3" fill="#ebc0a7" /></>}
  </svg>;
}
