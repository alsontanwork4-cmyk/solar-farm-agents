import { Cable, Camera, ChevronDown, CloudSun, Database, Server, Sun } from 'lucide-react';
import type { ReactNode } from 'react';

export type ConnectorKind = 'simulator' | 'supabase' | 'remote_mcp' | 'mcp' | 'telemetry' | 'weather' | 'inspection_media';
export type ConnectorCategory = 'builtin' | 'mcp' | 'files' | 'media';

export const kindIcons = { simulator: Sun, supabase: SupabaseMark, remote_mcp: Server, mcp: Cable, inspection_media: Camera, weather: CloudSun, telemetry: Database };
export const kindCategory: Record<ConnectorKind, ConnectorCategory> = {
  simulator: 'builtin', supabase: 'mcp', remote_mcp: 'mcp', mcp: 'mcp', telemetry: 'files', weather: 'files', inspection_media: 'media',
};

/** Supabase's brand mark (Simple Icons, CC0), drawn in its brand green on a dark tile. */
export function SupabaseMark({ size = 21 }: { size?: number; strokeWidth?: number }) {
  return <svg width={size} height={size} viewBox="0 0 24 24" fill="currentColor" aria-hidden="true" focusable="false">
    <path d="M11.9 1.036c-.015-.986-1.26-1.41-1.874-.637L.764 12.05C-.33 13.427.65 15.455 2.409 15.455h9.579l.113 7.51c.014.985 1.259 1.408 1.873.636l9.262-11.653c1.093-1.375.113-3.403-1.645-3.403h-9.642z" />
  </svg>;
}

export type RowStatus = { tone: 'connected' | 'attention' | 'neutral' | 'warning'; label: string };

/** The app-style tile used for a source in the registry, the gallery and the connected stack. */
export function ConnectorIcon({ kind, size = 'md' }: { kind: ConnectorKind; size?: 'sm' | 'md' | 'lg' }) {
  const Icon = kindIcons[kind];
  return <span className="connector-icon" data-kind={kind} data-size={size} aria-hidden="true">
    <Icon size={size === 'sm' ? 13 : size === 'lg' ? 26 : 21} strokeWidth={1.7} />
  </span>;
}

export function ConnectorRow({ name, id, kind, subtitle, description, enabled, health, status, expanded, children }: {
  name: string; id?: string; kind: ConnectorKind; subtitle: string; description?: string; enabled: boolean;
  health?: string; status?: RowStatus; expanded?: boolean; children: ReactNode;
}) {
  return <article className="connector-card" aria-label={name} data-source-id={id} data-kind={kind}>
    <details className="connector-disclosure" open={expanded}>
      <summary aria-label={`Manage ${name}`}>
        <ConnectorIcon kind={kind} />
        <span className="connector-identity"><strong>{name}</strong><span>{subtitle}</span></span>
        {status ? <span className="connector-status" data-tone={status.tone}>{status.label}</span>
          : <span className="connector-row-status">
            <span className="connector-state" data-enabled={enabled}>{kind === 'simulator' ? 'Built in' : enabled ? 'Enabled' : 'Disabled'}</span>
            {health === 'failed' && <span className="connector-attention">Needs attention</span>}
          </span>}
        <ChevronDown className="connector-chevron" size={16} aria-hidden="true" />
      </summary>
      <div className="connector-detail">
        {description && <p className="connector-description">{description}</p>}
        {children}
      </div>
    </details>
  </article>;
}
