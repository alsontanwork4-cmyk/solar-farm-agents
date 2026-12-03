import { Cable, Camera, ChevronDown, CloudSun, Database, DatabaseZap, Sun } from 'lucide-react';
import type { ReactNode } from 'react';

export function ConnectorRow({ name, id, kind, subtitle, enabled, health, expanded, children }: {
  name: string; id?: string; kind: string; subtitle: string; enabled: boolean;
  health?: string; expanded?: boolean; children: ReactNode;
}) {
  const Icon = kind === 'simulator' ? Sun : kind === 'supabase' ? DatabaseZap : kind === 'mcp' || kind === 'remote_mcp' ? Cable : kind === 'inspection_media' ? Camera : kind === 'weather' ? CloudSun : Database;
  return <article className="connector-card" aria-label={name} data-source-id={id}>
    <details className="connector-disclosure" open={expanded}>
      <summary aria-label={`Manage ${name}`}>
        <span className="connector-icon" data-kind={kind}><Icon size={20} strokeWidth={1.6} /></span>
        <span className="connector-identity"><strong>{name}</strong><span>{subtitle}</span></span>
        <span className="connector-row-status">
          <span className="connector-state" data-enabled={enabled}>{kind === 'simulator' ? 'Built in' : enabled ? 'Enabled' : 'Disabled'}</span>
          {health === 'failed' && <span className="connector-attention">Needs attention</span>}
        </span>
        <ChevronDown className="connector-chevron" size={16} />
      </summary>
      <div className="connector-detail">{children}</div>
    </details>
  </article>;
}
