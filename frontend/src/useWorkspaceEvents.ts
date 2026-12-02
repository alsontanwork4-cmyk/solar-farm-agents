import { useCallback, useEffect, useRef, useState } from 'react';
import { openEvents } from './api';
import type { ChatEvent, FarmEvent } from './api';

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

export function useWorkspaceEvents(persona: string, ready: boolean) {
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
    close: () => streamCloser.current?.(),
  };
}
