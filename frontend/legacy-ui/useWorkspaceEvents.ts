import { useCallback, useEffect, useRef, useState } from 'react';
import { openEvents, vsf, vsfEventTypes } from './api';
import type { ChatEvent, FarmEvent, VsfEvent } from './api';

export type SubscribeConversation = (listener: (activity: ChatEvent) => void) => () => void;

export const eventLabels: Record<FarmEvent['kind'], string> = {
  'farm.seeded': 'Canonical farm seeded',
  'resources.seeded': 'Field resources seeded',
  'field_ops.run': 'Field Ops fixture proof',
  'scenario.state_changed': 'Replay state changed',
  'scenario.skipped': 'Farm time skipped',
  'case.opened': 'Case opened in triage',
  'case.evidence_added': 'Case evidence updated',
  'case.diagnostic_activity': 'Platform task updated',
  'case.inspection_changed': 'Assigned inspection updated',
  'case.manager_decision': 'Farm Manager decision recorded',
  'case.steering_changed': 'Case control updated',
  'case.operator_request': 'Operator Alice decision requested',
  'portfolio.changed': 'Farm portfolio updated',
  'conversation.activity': 'Solar Operations activity',
  'farm.operational_fact': 'Operator-reported fact shared',
  'case.verification_registered': 'Recovery contract registered',
  'case.verification_started': 'Verification window started',
  'case.verification_evidence': 'Verification evidence updated',
  'case.verification_window_ready': 'Verification verdict recorded',
  'case.verification_window_expired': 'Verification window expired',
  'case.verification_window_scenario_ended': 'Scenario ended during verification',
  'farm.observed': 'Farm observations committed',
};

/** A fast platform clock emits a telemetry.tick per simulated 5 minutes; refresh farm data at most this often. */
export const PLATFORM_REFRESH_MS = 5_000;
const PLATFORM_RETRY_MS = 3_000;

/**
 * Run `action` at most once per `interval`: the first request runs at once, later ones within the
 * interval collapse into one trailing run, so the last change is never dropped.
 */
export function throttle(interval: number, action: () => void, now = () => performance.now()) {
  let last = -Infinity;
  let timer: ReturnType<typeof setTimeout> | undefined;
  const fire = () => {
    timer = undefined;
    last = now();
    action();
  };
  return {
    request() {
      if (timer !== undefined) return;
      const wait = last + interval - now();
      if (wait <= 0) fire();
      else timer = setTimeout(fire, wait);
    },
    cancel() {
      clearTimeout(timer);
      timer = undefined;
    },
  };
}

export type PlatformStatus = 'Off' | 'Connecting' | 'Live' | 'Reconnecting';

export type PlatformStream = {
  status: PlatformStatus;
  /** Bumps when platform farm data may have changed, at most once per PLATFORM_REFRESH_MS. */
  revision: number;
  /** Every platform event as it arrives, in seq order and once each, for views that need the event itself. */
  subscribe: (listener: (event: VsfEvent) => void) => () => void;
};

/** Follow /api/vsf/events while `enabled`. Reconnects resume after the last seq seen, without duplicates. */
export function usePlatformEvents(persona: string, enabled: boolean): PlatformStream {
  const [status, setStatus] = useState<PlatformStatus>('Off');
  const [revision, setRevision] = useState(0);
  const cursor = useRef(0);
  const listeners = useRef(new Set<(event: VsfEvent) => void>());
  const subscribe = useCallback((listener: (event: VsfEvent) => void) => {
    listeners.current.add(listener);
    return () => { listeners.current.delete(listener); };
  }, []);

  useEffect(() => {
    if (!enabled) {
      setStatus('Off');
      return;
    }
    let source: EventSource | undefined;
    let retry: ReturnType<typeof setTimeout> | undefined;
    const refresh = throttle(PLATFORM_REFRESH_MS, () => setRevision((value) => value + 1));
    setStatus('Connecting');

    const receive = (message: MessageEvent<string>) => {
      const seq = Number(message.lastEventId);
      if (!Number.isSafeInteger(seq) || seq <= cursor.current) return;
      let event: VsfEvent;
      try {
        event = JSON.parse(message.data) as VsfEvent;
      } catch {
        return;
      }
      if (event.seq !== seq || event.type !== message.type) return;
      cursor.current = seq;
      for (const listener of listeners.current) listener(event);
      refresh.request();
    };

    function connect() {
      retry = undefined;
      // The first connection replays from the start; a manual reconnect resumes after the last seq.
      // The browser's own reconnects send Last-Event-ID, which the gateway honours.
      const active = vsf.events(persona, cursor.current > 0 ? cursor.current : undefined);
      source = active;
      active.onopen = () => { if (source === active) setStatus('Live'); };
      active.onerror = () => {
        if (source !== active) return;
        setStatus('Reconnecting');
        // A refused stream (for example 503 while the platform is down) is closed for good: retry it ourselves.
        if (active.readyState === EventSource.CLOSED) {
          active.close();
          source = undefined;
          retry = setTimeout(connect, PLATFORM_RETRY_MS);
        }
      };
      for (const type of vsfEventTypes) active.addEventListener(type, receive);
    }

    connect();
    return () => {
      clearTimeout(retry);
      refresh.cancel();
      source?.close();
      source = undefined;
    };
  }, [persona, enabled]);

  return { status, revision, subscribe };
}

export function useWorkspaceEvents(persona: string, ready: boolean, platform = false) {
  const platformStream = usePlatformEvents(persona, ready && platform);
  const [status, setStatus] = useState<'Connecting' | 'Connected' | 'Reconnecting'>('Connecting');
  const [events, setEvents] = useState<FarmEvent[]>([]);
  const [reconnects, setReconnects] = useState(0);
  const [scopeChanges, setScopeChanges] = useState(0);
  const [revision, setRevision] = useState(0);
  const cursor = useRef(0);
  const opened = useRef(false);
  const [factRevision, setFactRevision] = useState(0);
  const [caseProgressRevision, setCaseProgressRevision] = useState(0);
  const streamCloser = useRef<() => void>(undefined);
  const conversationListeners = useRef(new Set<(activity: ChatEvent) => void>());
  const subscribeConversation: SubscribeConversation = useCallback((listener) => {
    conversationListeners.current.add(listener);
    return () => { conversationListeners.current.delete(listener); };
  }, []);

  useEffect(() => {
    if (!ready) return;
    let stream: EventSource | undefined;

    function connect() {
      if (stream || !navigator.onLine) return;
      const active = openEvents(persona, cursor.current);
      stream = active;
      active.onopen = () => {
        if (stream !== active) return;
        setStatus('Connected');
        if (opened.current) setReconnects((count) => count + 1);
        opened.current = true;
      };
      active.onerror = () => {
        if (stream === active) setStatus('Reconnecting');
      };
      const receive = (message: MessageEvent<string>) => {
        if (stream !== active) return;
        const id = Number(message.lastEventId);
        if (!Number.isSafeInteger(id) || id <= cursor.current) return;
        const event = JSON.parse(message.data) as FarmEvent;
        if (event.id !== id || event.kind !== message.type) return;
        cursor.current = id;
        if (event.kind === 'conversation.activity') {
          const activity = event.payload;
          if ('message_id' in activity) {
            for (const listener of conversationListeners.current) listener(activity);
          }
          return;
        }
        if (event.kind === 'farm.operational_fact') {
          setFactRevision(event.id);
          return;
        }
        if (event.kind.startsWith('case.') && event.kind !== 'case.evidence_added') {
          setCaseProgressRevision(event.id);
        }
        setRevision(event.workspace_revision);
        if (event.kind !== 'farm.observed' && event.kind !== 'case.evidence_added') {
          const clock = 'farm_id' in event.payload ? event.payload.replay : undefined;
          setEvents((history) => [
            ...(event.kind === 'scenario.state_changed' && clock?.state === 'ready'
              ? history.filter(({ payload }) => !('context' in payload && payload.context === 'simulation_capture'
                && (payload.simulation_run_id !== clock.run_id || payload.context_epoch !== clock.context_epoch))
                && !('record_kind' in payload && payload.run_id !== clock.run_id)
                && !('farm_id' in payload && payload.case_id && payload.run_id !== clock.run_id))
              : history),
            event,
          ]);
        }
      };
      active.addEventListener('conversation.scope_changed', () => {
        if (stream === active) setScopeChanges((count) => count + 1);
      });
      for (const kind of Object.keys(eventLabels)) {
        active.addEventListener(kind, receive);
      }
    }

    function disconnect() {
      stream?.close();
      stream = undefined;
    }

    function offline() {
      disconnect();
      setStatus('Reconnecting');
    }

    streamCloser.current = disconnect;
    window.addEventListener('online', connect);
    window.addEventListener('offline', offline);
    if (navigator.onLine) connect();
    else offline();

    return () => {
      disconnect();
      streamCloser.current = undefined;
      window.removeEventListener('online', connect);
      window.removeEventListener('offline', offline);
    };
  }, [persona, ready]);

  return {
    status, events, reconnects, scopeChanges, revision, factRevision, caseProgressRevision, subscribeConversation,
    platform: platformStream,
    close: () => streamCloser.current?.(),
  };
}
