import { useCallback, useEffect, useRef, useState } from 'react';
import { openEvents, vsf, vsfEventTypes } from './api';
import type { ChatEvent, FarmEvent, VsfEvent } from './api';

export type SubscribeConversation = (listener: (activity: ChatEvent) => void) => () => void;

/** The app's own event stream carries only conversation activity; the farm's events come from the platform. */
const eventKinds: FarmEvent['kind'][] = ['conversation.activity'];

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
  const [reconnects, setReconnects] = useState(0);
  const [scopeChanges, setScopeChanges] = useState(0);
  const [revision, setRevision] = useState(0);
  const cursor = useRef(0);
  const opened = useRef(false);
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
        setRevision(event.workspace_revision);
        const activity = event.payload;
        if ('message_id' in activity) {
          for (const listener of conversationListeners.current) listener(activity);
        }
      };
      active.addEventListener('conversation.scope_changed', () => {
        if (stream === active) setScopeChanges((count) => count + 1);
      });
      for (const kind of eventKinds) {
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
    status, reconnects, scopeChanges, revision, subscribeConversation,
    platform: platformStream,
    close: () => streamCloser.current?.(),
  };
}
