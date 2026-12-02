import { ClipboardList, GitCommitHorizontal } from 'lucide-react';
import type { ReactNode } from 'react';
import { CaseDetails } from './CaseDetails';
import type { CaseDetail, FarmEvent, ReplayClock } from './api';
import { assetHref } from './FarmMap';
import { ReplaySkipDetails } from './ReplayPanel';
import { eventLabels } from './useWorkspaceEvents';

export function CaseTimeline({ events, revision, detail, hasCases, runId, error, persona, refresh, clock, canBrowse, operator = false, inspectionActivity, recordedPane }: {
  events: FarmEvent[];
  revision: number;
  detail?: CaseDetail;
  hasCases: boolean;
  runId?: string;
  error?: string;
  persona: string;
  clock?: ReplayClock;
  canBrowse: boolean;
  operator?: boolean;
  inspectionActivity: number;
  refresh: () => void;
  recordedPane?: ReactNode;
}) {
  const latestByRun = new Map(events.filter((event) => event.kind === 'field_ops.run').map((event) => [event.entity_id, event.id]));
  const activity = events.filter((event) => {
    if (event.kind === 'conversation.activity') return false;
    if (recordedPane) return true;
    if (event.kind === 'scenario.skipped') return 'farm_id' in event.payload && event.payload.replay?.run_id === runId;
    if (event.kind === 'field_ops.run') return latestByRun.get(event.entity_id) === event.id;
    if (event.kind === 'case.evidence_added' || event.kind === 'case.diagnostic_activity' || event.kind === 'case.verification_evidence') return false;
    if (event.kind === 'case.manager_decision' && !('farm_id' in event.payload && event.payload.manager_decision_id)) return false;
    if (event.kind === 'case.inspection_changed' && !('farm_id' in event.payload && event.payload.inspection_job_id
        && event.payload.inspection_transition !== 'reasoning')) return false;
    return !('farm_id' in event.payload && event.payload.case_id && event.payload.run_id !== runId);
  });
  return (
    <section className="card timeline-card" id="case-timeline" aria-labelledby="timeline-title">
      <div className="section-top">
        <div className="section-title"><ClipboardList size={18} /><h2 id="timeline-title">Case timeline</h2></div>
        <span className="quiet-label">Snapshot revision {revision}</span>
      </div>
      <div className="timeline-body">
        {error && <p role="alert" className="case-problem">{error}</p>}
        {recordedPane ?? (detail ? <CaseDetails key={detail.id} detail={detail} persona={persona} refresh={refresh}
          clock={clock} canBrowse={canBrowse} operator={operator} inspectionActivity={inspectionActivity} /> : (
          <p className="timeline-empty">{hasCases ? 'Select a case to see its evidence and task.' : 'No cases have been opened.'}</p>
        ))}
        {activity.length > 0 && (
          <>
            <h3>Workspace activity</h3>
            <ol className="activity-list">
              {activity.map((event) => (
                <li key={event.id}>
                  <GitCommitHorizontal className="activity-icon" size={18} aria-hidden="true" />
                  {'farm_id' in event.payload ? (<>
                    <div>
                      <span>{event.kind === 'scenario.skipped' ? eventLabels[event.kind] : event.payload.replay ? `Replay ${event.payload.replay.state}` : event.payload.inspection_transition
                        ? event.payload.inspection_transition === 'returned' ? 'Returned to service'
                          : `Inspection ${event.payload.inspection_transition}` : eventLabels[event.kind]}</span>
                      {recordedPane ? <small>{event.payload.asset_id ?? event.payload.farm_id} · event {event.id}</small> :
                      <a href={assetHref(event.payload.asset_id ?? event.payload.farm_id, event.payload.case_id ?? undefined)}>
                        {event.payload.asset_id ?? event.payload.farm_id}
                      </a>}
                      {event.kind === 'scenario.skipped' && event.payload.replay?.last_skip && (
                        <div><ReplaySkipDetails skip={event.payload.replay.last_skip} /></div>
                      )}
                    </div>
                    <time dateTime={event.farm_time} title={`Farm ${event.farm_time} · Committed ${event.wall_time}`}>
                      {event.payload.replay ? `${event.payload.replay.solar_time} solar` : `${event.farm_time.slice(11, 16)} civil`}
                    </time>
                  </>) : 'context' in event.payload ? (<>
                    <div>
                      <span>{event.payload.context === 'simulation_capture' ? 'Field Ops capture inspection' : eventLabels[event.kind]}</span>
                      <small> · {event.payload.context === 'simulation_capture' ? event.payload.capture_id.slice(-8) : event.payload.fixture_id} · {event.payload.status.replace('_', ' ')}</small>
                    </div>
                    <time dateTime={event.wall_time} title="Wall time">{new Date(event.wall_time).toLocaleTimeString()}</time>
                  </>) : null}
                </li>
              ))}
            </ol>
          </>
        )}
      </div>
    </section>
  );
}
