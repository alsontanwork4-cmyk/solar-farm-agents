import { Clock3, FastForward, Pause, Play } from 'lucide-react';
import { useEffect, useState } from 'react';
import { vsf } from './api';
import type { VsfClockInput, VsfPlayback } from './api';
import { formatNumber, formatPlatformTime, platformTime } from './vsfFormat';
import './platform-status.css';

/** Speeds the operator can pick; the platform takes any multiplier from 0 to 100. */
const SPEEDS = [1, 4, 10] as const;
/** How often the panel re-reads /health while it is shown, so a running clock and an outage both show. */
const POLL_MS = 5_000;
const STEP_MINUTES = 5;

type ClockState = 'running' | 'paused' | 'finished' | 'unavailable';
const stateLabels: Record<ClockState, string> = {
  running: 'Running', paused: 'Paused', finished: 'End of data', unavailable: 'Unavailable',
};

const problem = (reason: unknown, fallback: string) => reason instanceof Error ? reason.message : fallback;
const aborted = (reason: unknown) => reason instanceof DOMException && reason.name === 'AbortError';

/**
 * The platform's replay clock from /health (time, paused, speed, data end) and, for the operator only,
 * pause/resume, speed 1×/4×/10× and "+5 min" through POST /api/vsf/admin/clock. The clock only moves
 * forward: there is no rewind or set-time control. Re-reads on platform events (`revision`), every
 * few seconds, and after each change; the last confirmed reading stays when a read fails.
 */
export function ClockPanel({ persona, operator, revision, changed }: {
  persona: string;
  operator: boolean;
  revision: number;
  /** Called after the platform accepted a change, so views that show the clock can refresh. */
  changed?: () => void;
}) {
  const [playback, setPlayback] = useState<VsfPlayback>();
  const [ready, setReady] = useState<boolean>();
  const [readError, setReadError] = useState<string>();
  const [actionError, setActionError] = useState<string>();
  const [pending, setPending] = useState(false);
  const [poll, setPoll] = useState(0);

  useEffect(() => {
    const timer = setInterval(() => setPoll((value) => value + 1), POLL_MS);
    return () => clearInterval(timer);
  }, []);

  useEffect(() => {
    const controller = new AbortController();
    vsf.health(persona, controller.signal).then((health) => {
      setReady(health.status === 'ready');
      setPlayback(health.playback);
      setReadError(undefined);
    }).catch((reason: unknown) => {
      if (aborted(reason)) return;
      setReady(false);
      setReadError(problem(reason, 'Could not read the platform clock.'));
    });
    return () => controller.abort();
  }, [persona, revision, poll]);

  async function send(body: VsfClockInput) {
    setPending(true);
    setActionError(undefined);
    try {
      const reply = await vsf.clock(persona, body);
      setPlayback((current) => ({ ...current, ...reply.data }));
      changed?.();
    } catch (reason) {
      setActionError(problem(reason, 'Could not change the platform clock.'));
    } finally {
      setPending(false);
    }
  }

  const at = platformTime(playback?.time);
  const state: ClockState | undefined = ready === false ? 'unavailable'
    : !playback ? undefined : playback.end_of_data ? 'finished' : playback.paused ? 'paused' : 'running';
  const disabled = pending || state === 'unavailable' || !playback;
  const finished = state === 'finished';

  return (
    <section className="card replay-card clock-panel" id="platform-clock" aria-labelledby="platform-clock-title">
      <div className="section-top replay-header">
        <div className="section-title"><Clock3 size={18} /><h2 id="platform-clock-title">Platform clock</h2></div>
        <div className="replay-controls">
          {state && <span className="replay-state" role="status" aria-label="Clock state" data-state={state}>{stateLabels[state]}</span>}
          {operator && playback && <>
            <button type="button" className="replay-primary" disabled={disabled || (finished && playback.paused)}
              onClick={() => void send({ paused: !playback.paused })}>
              {playback.paused ? <Play size={15} aria-hidden="true" /> : <Pause size={15} aria-hidden="true" />}
              {playback.paused ? 'Resume' : 'Pause'}
            </button>
            <button type="button" disabled={disabled || finished} onClick={() => void send({ advance_minutes: STEP_MINUTES })}>
              <FastForward size={14} aria-hidden="true" /> +{STEP_MINUTES} min
            </button>
            <span className="clock-speeds" role="group" aria-label="Clock speed">
              {SPEEDS.map((speed) => <button type="button" key={speed} aria-pressed={playback.speed === speed}
                disabled={disabled} onClick={() => void send({ speed })}>{speed}×</button>)}
            </span>
          </>}
        </div>
      </div>
      <div className="replay-body">
        {playback ? <dl className="replay-readouts">
          <div><dt>Farm time</dt><dd>{at ? <><time aria-label="Farm time" dateTime={playback.time}>{at.time} {at.zone}</time>{' '}
            <small>{at.date}</small></> : 'unknown'}</dd></div>
          <div><dt>Speed</dt><dd>{formatNumber(playback.speed)}<small>× farm time</small></dd></div>
          <div><dt>Data ends</dt><dd className="clock-data-end">{formatPlatformTime(playback.data_end)}</dd></div>
        </dl> : !readError && <p role="status" className="loading">Reading the platform clock…</p>}
        <p className="case-rule-note">
          {operator
            ? 'The platform clock only moves forward. Pausing it does not stop agent work on a case.'
            : 'Only the operator can change the platform clock.'}
        </p>
        {readError && <p className="clock-read-error" role="status">{readError}{playback && ' Showing the last confirmed time.'}</p>}
        {actionError && <p className="replay-error" role="alert">{actionError}</p>}
      </div>
    </section>
  );
}
