import { useEffect, useRef, useState } from 'react';
import type { VsfEvent } from './api';
import type { PlatformStream } from './useWorkspaceEvents';

/**
 * The platform records every human read of an incident-linked object (get_incident, get_task, …) as
 * an `action` + `observation` pair on that incident's timeline and emits an `incident.step` by
 * `human`. Those echoes come from this UI's own reads, so they must never trigger another read.
 */
export function isOwnReadEcho(event: VsfEvent) {
  return event.type === 'incident.step' && event.data.agent === 'human';
}

/**
 * A counter that moves when a matching platform event arrives, after `delayMs` of quiet so a burst
 * of agent steps costs one re-read. Effects that read the platform depend on it instead of a timer.
 */
export function useEventRevision(stream: PlatformStream, match: (event: VsfEvent) => boolean, delayMs = 0) {
  const [revision, setRevision] = useState(0);
  const latest = useRef(match);
  latest.current = match;
  const { subscribe } = stream;
  useEffect(() => {
    let timer: ReturnType<typeof setTimeout> | undefined;
    const unsubscribe = subscribe((event) => {
      if (isOwnReadEcho(event) || !latest.current(event)) return;
      if (!delayMs) {
        setRevision((value) => value + 1);
        return;
      }
      clearTimeout(timer);
      timer = setTimeout(() => setRevision((value) => value + 1), delayMs);
    });
    return () => {
      clearTimeout(timer);
      unsubscribe();
    };
  }, [subscribe, delayMs]);
  return revision;
}

export const aborted = (reason: unknown) => reason instanceof DOMException && reason.name === 'AbortError';
export const problem = (reason: unknown, fallback: string) => reason instanceof Error ? reason.message : fallback;
