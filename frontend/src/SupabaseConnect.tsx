import { useEffect, useRef, useState } from 'react';
import type { FormEvent } from 'react';
import { Check, ChevronRight, LoaderCircle } from 'lucide-react';
import { editConnector, listSupabaseProjects, loadConnectors, removeConnector, startSupabaseSignIn, testSupabase } from './connectorApi';
import type { SnapshotGrant, SupabaseConnector, SupabaseProject } from './connectorApi';
import { ConnectorIcon } from './ConnectorRow';
import { roles } from './SnapshotSetup';
import { goToSignIn, listenForSignIn, openSignInWindow } from './supabaseSignIn';

export type ConnectStep = 'signing-in' | 'project' | 'access';
type Step = ConnectStep | 'done';
type Role = SnapshotGrant['role'];
type Identity = SnapshotGrant['identities'][number];

/** Where the connect flow starts: a fresh source, a returning sign-in, or a step of an existing source. */
export type ConnectStart = { source: SupabaseConnector; step: ConnectStep; fresh?: boolean; popup?: Window | null; error?: string };

const TOKENS_URL = 'https://supabase.com/dashboard/account/tokens';
const roleOrder: Role[] = ['platform_engineer', 'farm_manager', 'field_ops_manager'];

function listNames(names: string[]) {
  return names.length < 2 ? names.join('') : `${names.slice(0, -1).join(', ')} and ${names[names.length - 1]}`;
}

/**
 * Connect Supabase the way an app gallery does: sign in at Supabase in its own window,
 * pick one of your projects, choose which agents may query it, done. Agents only ever
 * get read-only table listing and SELECT queries on that one project.
 */
export function SupabaseConnect({ start, persona, close, changed }: {
  start: ConnectStart; persona: string; close: () => void; changed: (next?: SupabaseConnector) => void;
}) {
  const dialog = useRef<HTMLDialogElement>(null);
  const [source, setSource] = useState(start.source);
  const [step, setStep] = useState<Step>(start.step);
  const [error, setError] = useState(start.error ?? '');
  const [busy, setBusy] = useState('');
  const [projects, setProjects] = useState<SupabaseProject[]>();
  const [selectedRoles, setSelectedRoles] = useState<Role[]>(() => {
    const granted = start.source.grants.map((grant) => grant.role);
    return granted.length ? granted : ['platform_engineer'];
  });
  const [asset, setAsset] = useState(start.source.resources[0] ?? start.source.assets[0] ?? '');
  const identity: Identity = persona === 'bob' ? 'bob' : 'alice';

  useEffect(() => { dialog.current?.showModal(); }, []);

  useEffect(() => {
    if (!start.popup) return;
    // The window was opened on the click; send it to Supabase once the backend has the sign-in page.
    startSupabaseSignIn(persona, start.source).then((url) => goToSignIn(url, start.popup ?? null)).catch((reason: Error) => {
      start.popup?.close(); setError(reason.message);
    });
  }, [persona, start]);

  useEffect(() => {
    if (step !== 'signing-in') return;
    return listenForSignIn((result) => {
      if (result.source !== source.id) return false;
      changed();
      if (result.outcome !== 'signed_in') {
        setError('Sign-in didn’t finish. It was turned down, failed or took too long.');
        return true;
      }
      // Signing in moved the source to a new revision. Continue from the stored state.
      loadConnectors(persona, new AbortController().signal).then((items) => {
        const signedIn = items.find((item): item is SupabaseConnector => item.id === source.id && item.kind === 'supabase');
        if (!signedIn) throw new Error('This Supabase connection was removed.');
        setSource(signedIn); setError(''); setStep('project');
      }).catch((reason: Error) => setError(reason.message));
      return true;
    });
  }, [step, source.id, persona, changed]);

  useEffect(() => {
    if (step !== 'project') return;
    const controller = new AbortController();
    setProjects(undefined);
    listSupabaseProjects(persona, source.id, controller.signal).then((items) => {
      if (!controller.signal.aborted) setProjects(items);
    }).catch((reason: Error) => {
      if (!controller.signal.aborted) { setProjects([]); setError(reason.message); }
    });
    return () => controller.abort();
  }, [step, persona, source.id]);

  function signIn() {
    const popup = openSignInWindow();
    setError(''); setStep('signing-in');
    startSupabaseSignIn(persona, source).then((url) => goToSignIn(url, popup)).catch((reason: Error) => {
      popup?.close(); setError(reason.message);
    });
  }

  async function run(label: string, action: () => Promise<void>) {
    setBusy(label); setError('');
    try { await action(); } catch (reason) { setError((reason as Error).message); } finally { setBusy(''); }
  }

  function submitToken(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const field = event.currentTarget.elements.namedItem('supabase-token') as HTMLInputElement;
    const token = field.value.trim();
    field.value = '';
    void run('Saving the token…', async () => {
      const next = await editConnector(persona, source.id, { revision: source.revision, config: {
        kind: 'supabase', name: source.name, auth: 'token', token, project_ref: source.config.project_ref ?? null } });
      if (next.kind !== 'supabase') return;
      setSource(next); changed(next); setStep('project');
    });
  }

  function choose(project: SupabaseProject) {
    void run(`Checking ${project.name}…`, async () => {
      const edited = await editConnector(persona, source.id, { revision: source.revision, config: {
        kind: 'supabase', name: project.name, project_ref: project.ref, auth: source.config.auth } });
      if (edited.kind !== 'supabase') return;
      const test = await testSupabase(persona, edited);
      const next = { ...edited, revision: test.revision, last_test: test, health: test.passed ? 'healthy' as const : 'failed' as const };
      setSource(next); changed(next);
      if (!test.passed) throw new Error(test.issue?.detail ?? `Couldn’t read ${project.name}.`);
      if (!edited.assets.includes(asset)) setAsset(edited.assets[0] ?? '');
      setStep('access');
    });
  }

  function grant(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    void run('Connecting…', async () => {
      const next = await editConnector(persona, source.id, { revision: source.revision, resources: [asset], enabled: true,
        grants: roleOrder.filter((role) => selectedRoles.includes(role)).map((role) => ({ role, identities: [identity] })) });
      if (next.kind !== 'supabase') return;
      setSource(next); changed(next); setStep('done');
    });
  }

  async function dismiss() {
    // Cancelling a brand-new connection before sign-in leaves nothing behind.
    if (start.fresh && !source.signed_in) {
      await removeConnector(persona, source).then(() => changed(undefined), () => changed());
    }
    close();
  }

  const project = source.config.project_ref ? source.name : 'your project';
  return <dialog ref={dialog} className="connect-dialog" aria-labelledby="connect-title"
    onCancel={(event) => { event.preventDefault(); void dismiss(); }}>
    <header>
      <ConnectorIcon kind="supabase" size="lg" />
      <div>
        <h2 id="connect-title">{step === 'done' ? 'Supabase is connected' : 'Connect Supabase'}</h2>
        <p>{step === 'signing-in' ? 'Sign in to Supabase and allow access.'
          : step === 'project' ? 'Choose the project agents can read.'
          : step === 'access' ? `Choose who can query ${project}.`
          : `${listNames((Object.keys(roles) as Role[]).filter((role) => source.grants.some((item) => item.role === role))
            .map((role) => roles[role]))} can query ${project} from their next message.`}</p>
      </div>
    </header>

    {step !== 'done' && <ol className="connect-steps" aria-label="Steps">
      {(['signing-in', 'project', 'access'] as const).map((item, index) => <li key={item}
        aria-current={item === step ? 'step' : undefined}
        data-done={(['signing-in', 'project', 'access'] as const).indexOf(step as ConnectStep) > index}>
        {['Sign in', 'Project', 'Agents'][index]}</li>)}
    </ol>}

    {step === 'signing-in' && <section className="connect-body">
      {error ? <p role="alert" className="connect-error">{error}</p>
        : <p role="status" className="connect-waiting"><LoaderCircle className="spin" size={16} aria-hidden="true" />
          Waiting for you to finish in the Supabase window…</p>}
      <div className="connect-actions">
        <button type="button" className={error ? 'primary-action' : undefined} onClick={signIn}>{error ? 'Try again' : 'Reopen sign-in window'}</button>
        <button type="button" onClick={() => void dismiss()}>Cancel</button>
      </div>
      <details className="connect-advanced">
        <summary>Advanced: use an access token</summary>
        <form onSubmit={submitToken}>
          <label>Access token<input name="supabase-token" type="password" autoComplete="new-password" maxLength={512} required /></label>
          <p className="muted">For a machine without a browser. Create one at <a href={TOKENS_URL} target="_blank" rel="noreferrer">Account › Access Tokens</a> with
            Projects: Read and Database: Read. It stays on the backend and agents never see it.</p>
          <button type="submit" disabled={!!busy}>Use token</button>
        </form>
      </details>
    </section>}

    {step === 'project' && <section className="connect-body">
      {!projects && <p role="status" className="connect-waiting"><LoaderCircle className="spin" size={16} aria-hidden="true" /> Reading your projects…</p>}
      {projects && !projects.length && !error && <p className="muted">This account has no projects yet. Create one at supabase.com, then try again.</p>}
      {!!projects?.length && <ul className="connect-projects" aria-label="Your Supabase projects">
        {projects.map((item) => <li key={item.ref}>
          <button type="button" disabled={!!busy} aria-current={item.ref === source.config.project_ref ? 'true' : undefined}
            onClick={() => choose(item)}>
            <span><strong>{item.name}</strong><span>{[item.region, item.ref].filter(Boolean).join(' · ')}</span></span>
            {item.status && item.status !== 'ACTIVE_HEALTHY' && <span className="connect-badge">{item.status.toLowerCase().replaceAll('_', ' ')}</span>}
            <ChevronRight size={16} aria-hidden="true" />
          </button>
        </li>)}
      </ul>}
      {busy && <p role="status" className="connect-waiting"><LoaderCircle className="spin" size={16} aria-hidden="true" /> {busy}</p>}
      {error && <p role="alert" className="connect-error">{error}</p>}
      <div className="connect-actions">
        {error && <button type="button" onClick={signIn}>Sign in again</button>}
        <button type="button" onClick={close}>Finish later</button>
      </div>
    </section>}

    {step === 'access' && <form className="connect-body" onSubmit={grant}>
      <fieldset disabled={!!busy}>
        <legend>Agents</legend>
        {roleOrder.map((role) => <label key={role} className="connect-check">
          <input type="checkbox" checked={selectedRoles.includes(role)}
            onChange={() => setSelectedRoles(selectedRoles.includes(role) ? selectedRoles.filter((item) => item !== role) : [...selectedRoles, role])} />
          {roles[role]}
        </label>)}
      </fieldset>
      {source.assets.length > 1 && <label className="connect-asset">Farm asset this project describes
        <select value={asset} onChange={(event) => setAsset(event.target.value)} disabled={!!busy}>
          {source.assets.map((item) => <option key={item}>{item}</option>)}
        </select></label>}
      <p className="muted">Read only: agents can list tables and run SELECT queries. Every result is cited as untrusted database content.</p>
      {busy && <p role="status" className="connect-waiting"><LoaderCircle className="spin" size={16} aria-hidden="true" /> {busy}</p>}
      {error && <p role="alert" className="connect-error">{error}</p>}
      <div className="connect-actions">
        <button type="submit" className="primary-action" disabled={!!busy || !selectedRoles.length || !asset}>Connect</button>
        <button type="button" onClick={() => setStep('project')} disabled={!!busy}>Back</button>
      </div>
    </form>}

    {step === 'done' && <section className="connect-body">
      <p className="connect-done"><Check size={16} aria-hidden="true" /> {source.name} · read only · {source.config.project_ref}</p>
      <div className="connect-actions"><button type="button" className="primary-action" onClick={close} autoFocus>Done</button></div>
    </section>}
  </dialog>;
}
