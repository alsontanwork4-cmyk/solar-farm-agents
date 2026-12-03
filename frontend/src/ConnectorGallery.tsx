import { Search } from 'lucide-react';
import { useId } from 'react';
import { ConnectorIcon, type ConnectorCategory, type ConnectorKind } from './ConnectorRow';

export type SetupKind = Exclude<ConnectorKind, 'simulator'>;

/** Source types the backend can actually set up. Each one opens its real setup form. */
export const catalog: { kind: SetupKind; name: string; description: string; detail: string }[] = [
  { kind: 'supabase', name: 'Supabase', description: 'Sign in, pick a project, and agents can query its database read only',
    detail: 'Sign in with your Supabase account. Agents get read-only table listing and SELECT queries on one project.' },
  { kind: 'remote_mcp', name: 'MCP server', description: 'Any HTTPS MCP server; approve its read-only tools',
    detail: 'Paste the server URL and token. Test lists its tools; approve only the read-only ones each agent needs.' },
  { kind: 'mcp', name: 'Demo meter (MCP)', description: 'The reviewed synthetic meter listener for this demo',
    detail: 'Test discovers the meter read; grant each agent only the reads it needs.' },
  { kind: 'telemetry', name: 'Telemetry file', description: 'CSV or JSON readings mapped to farm assets',
    detail: 'Power, energy, voltage and current snapshots from your SCADA export.' },
  { kind: 'weather', name: 'Weather file', description: 'Irradiance, temperature, wind and rain',
    detail: 'Station or forecast snapshots the agents compare against production.' },
  { kind: 'inspection_media', name: 'Inspection media', description: 'Drone RGB and IR frames, JPEG or Y4M',
    detail: 'Frames bound to an asset for Field Ops to describe and cite.' },
];

export const categories: { id: 'all' | ConnectorCategory; label: string }[] = [
  { id: 'all', label: 'All' },
  { id: 'builtin', label: 'Built in' },
  { id: 'mcp', label: 'MCP servers' },
  { id: 'files', label: 'Data files' },
  { id: 'media', label: 'Inspection media' },
];

export function ConnectorToolbar({ query, setQuery, category, setCategory }: {
  query: string; setQuery: (query: string) => void;
  category: 'all' | ConnectorCategory; setCategory: (category: 'all' | ConnectorCategory) => void;
}) {
  return <div className="connector-toolbar">
    <label className="connector-search">
      <Search size={16} aria-hidden="true" />
      <input type="search" value={query} onChange={(event) => setQuery(event.target.value)}
        placeholder="Search connectors" aria-label="Search connectors" />
    </label>
    <div className="connector-chips" role="group" aria-label="Connector categories">
      {categories.map((item) => <button key={item.id} type="button" aria-pressed={category === item.id}
        onClick={() => setCategory(item.id)}>{item.label}</button>)}
    </div>
  </div>;
}

export function ConnectorGallery({ entries, connect, disabled }: {
  entries: typeof catalog; connect: (kind: SetupKind) => void; disabled: boolean;
}) {
  const title = useId();
  return <section className="connector-section" aria-labelledby={title}>
    <div className="connector-section-head">
      <h3 id={title}>Add a source</h3>
      <span>Every source starts disabled until it passes a test and you grant agent access.</span>
    </div>
    <ul className="connector-gallery">
      {entries.map((entry) => <li key={entry.kind} title={entry.detail}>
        <ConnectorIcon kind={entry.kind} size="lg" />
        <span className="connector-identity"><strong>{entry.name}</strong><span>{entry.description}</span></span>
        <button type="button" className="connector-connect" aria-label={`Connect ${entry.name}`} disabled={disabled}
          onClick={() => connect(entry.kind)}>Connect</button>
      </li>)}
    </ul>
  </section>;
}

export function ConnectedStack({ kinds }: { kinds: ConnectorKind[] }) {
  if (!kinds.length) return null;
  return <span className="connector-stack">
    <span className="connector-stack-icons">{kinds.slice(0, 5).map((kind, index) => <ConnectorIcon key={index} kind={kind} size="sm" />)}</span>
    <span>{kinds.length} connected</span>
  </span>;
}
