import { Camera, Play, Square } from 'lucide-react';
import { useEffect, useState } from 'react';
import { frameUrl, loadFieldOps, startFieldOps, stopFieldOps } from './api';
import type { Asset, FarmEvent, Fixture, InspectionRun, ReplayClock } from './api';
import { assetHref } from './FarmMap';
import { InspectionEvidence } from './InspectionEvidence';
import { InspectionReport } from './InspectionReport';

function newestRun(local: InspectionRun | undefined, streamed: InspectionRun | undefined) {
  if (!local || !streamed) return local ?? streamed;
  if (local.id === streamed.id) return streamed.revision >= local.revision ? streamed : local;
  return Date.parse(streamed.started_at) >= Date.parse(local.started_at) ? streamed : local;
}
export function FieldOps({ persona, events, showFixture, clock, asset, reconnects }: {
  persona: string;
  events: FarmEvent[];
  showFixture: boolean;
  clock: ReplayClock | undefined;
  asset: Asset;
  reconnects: number;
}) {
  const [fixtures, setFixtures] = useState<Fixture[]>([]);
  const [selection, setSelection] = useState<Fixture['id']>();
  const [localRun, setLocalRun] = useState<InspectionRun>();
  const [pending, setPending] = useState(false);
  const [error, setError] = useState<{ context: InspectionRun['context'] | 'load'; message: string }>();
  const reports = new Map<string, InspectionRun>();
  const observed = events.flatMap(({ payload }) => 'trace_id' in payload ? [payload] : []);
  let run: InspectionRun | undefined;
  for (const item of localRun ? [...observed, localRun] : observed) {
    if (item.context === 'simulation_capture' && (
      item.simulation_run_id !== clock?.run_id || item.context_epoch !== clock.context_epoch
    )) continue;
    const evidenceId = item.context === 'simulation_capture' ? item.capture_id : item.fixture_id;
    reports.set(evidenceId, newestRun(reports.get(evidenceId), item)!);
    run = newestRun(run, item);
  }
  const active = run?.status === 'running' || run?.status === 'stopping';
  const lastFixture = run?.context === 'standalone_fixture' ? run : undefined;
  const fixture = fixtures.find(({ id }) => id === (active && lastFixture ? lastFixture.fixture_id : selection ?? lastFixture?.fixture_id)) ?? fixtures[0];
  const visibleRun = fixture ? reports.get(fixture.id) : undefined;
  const fixtureActive = active && run?.context === 'standalone_fixture';

  useEffect(() => {
    const controller = new AbortController();
    loadFieldOps(persona, controller.signal, showFixture).then(({ fixtures: catalog, latest }) => {
      if (controller.signal.aborted) return;
      setFixtures(catalog);
      setLocalRun((current) => newestRun(current, latest));
    }).catch((problem: Error) => {
      if (!controller.signal.aborted) setError({ context: 'load', message: problem.message });
    });
    return () => controller.abort();
  }, [persona, showFixture, reconnects]);

  async function issueCommand(selection: { fixture_id: Fixture['id'] } | { capture_id: string }) {
    if (pending) return;
    setPending(true);
    setError(undefined);
    try {
      const updated = active && run ? await stopFieldOps(persona, run.id) : await startFieldOps(persona, selection);
      setLocalRun(updated);
    } catch (problem) {
      setError({
        context: 'capture_id' in selection ? 'simulation_capture' : 'standalone_fixture',
        message: problem instanceof Error ? problem.message : 'The Field Ops command failed.',
      });
    } finally {
      setPending(false);
    }
  }

  return (<>
    {clock && <InspectionEvidence
      key={`${clock.run_id}:${clock.context_epoch}`}
      persona={persona} clock={clock} asset={asset} reconnects={reconnects}
      reports={reports} running={active && run?.context === 'simulation_capture' ? run : undefined}
      runDisabled={pending || fixtureActive} runError={error?.context !== 'standalone_fixture' ? error?.message : undefined}
      onRun={(capture_id) => issueCommand({ capture_id })}
    />}
    {showFixture && <section className="card field-ops" id="field-ops" aria-labelledby="field-ops-title">
      <div className="section-top">
        <div className="section-title"><Camera size={18} /><h2 id="field-ops-title">Field Ops inspection</h2></div>
        <span className="quiet-label">Standalone fixture proof · Read only</span>
      </div>
      <div className="field-ops-body">
        <div className="field-ops-controls">
          <label><span>Inspection fixture</span>
            <select value={fixture?.id ?? ''} disabled={!fixture || fixtureActive || pending}
              onChange={(e) => setSelection(fixtures.find(({ id }) => id === e.target.value)?.id)}>
              {fixtures.map(({ id }) => <option key={id}>{id}</option>)}
            </select>
          </label>
          <button type="button" className="field-ops-command" data-active={fixtureActive}
            onClick={() => fixture && issueCommand({ fixture_id: fixture.id })}
            disabled={!fixture || pending || (active && !fixtureActive) || run?.status === 'stopping'}>
            {fixtureActive ? <Square size={14} /> : <Play size={14} />} {fixtureActive ? 'Stop' : 'Run inspection'}
          </button>
        </div>
        {error && error.context !== 'simulation_capture' && <p role="alert" className="field-ops-problem">{error.message}</p>}
        <div className="field-ops-grid">
          <div className="field-ops-evidence">
            {fixture && (
              <>
                <div className="field-ops-frames">
                  {fixture.frames.map((frame) => (
                    <figure key={frame.id}>
                      <a href={frameUrl(persona, frame.id)} aria-label={`Open ${frame.modality} frame ${frame.id}`}>
                        <img src={frameUrl(persona, frame.id)} alt={`${frame.modality} evidence`} width={frame.width_px} height={frame.height_px} />
                      </a>
                      <figcaption>{frame.modality === 'IR' ? 'Colorized IR' : 'RGB'} <code>{frame.id}</code></figcaption>
                    </figure>
                  ))}
                </div>
                <p className="field-ops-capture"><a href={assetHref(fixture.asset_id)}>{fixture.asset_id}</a> · {fixture.captured_at.slice(11, 16)} fixture time · No radiometry</p>
              </>
            )}
          </div>
          <InspectionReport run={visibleRun} />
        </div>
      </div>
    </section>}
  </>);
}
