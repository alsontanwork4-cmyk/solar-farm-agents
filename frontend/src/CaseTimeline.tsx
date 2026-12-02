import { ClipboardList, GitCommitHorizontal } from 'lucide-react';
import type { FarmEvent } from './api';
import { assetHref } from './FarmMap';
import { eventLabels } from './useWorkspaceEvents';

export function CaseTimeline({ events, revision }: { events: FarmEvent[]; revision: number }) {
  const latestByRun = new Map(events.filter((event) => event.kind === 'field_ops.run').map((event) => [event.entity_id, event.id]));
  const activity = events.filter((event) => event.kind !== 'field_ops.run' || latestByRun.get(event.entity_id) === event.id);
  return (
    <section className="card timeline-card" id="case-timeline" aria-labelledby="timeline-title">
      <div className="section-top">
        <div className="section-title"><ClipboardList size={18} /><h2 id="timeline-title">Case timeline</h2></div>
        <span className="quiet-label">Snapshot revision {revision}</span>
      </div>
      <div className="timeline-body">
        <p className="timeline-empty">No cases have been opened.</p>
        {activity.length > 0 && (
          <>
            <h3>Workspace activity</h3>
            <ol className="activity-list">
              {activity.map((event) => (
                <li key={event.id}>
                  <GitCommitHorizontal className="activity-icon" size={18} aria-hidden="true" />
                  {'farm_id' in event.payload ? (<>
                    <div>
                      <span>{event.payload.replay ? `Replay ${event.payload.replay.state}` : eventLabels[event.kind]}</span>
                      <a href={assetHref(event.payload.farm_id)}>{event.payload.farm_id}</a>
                    </div>
                    <time dateTime={event.farm_time} title={`Farm ${event.farm_time} · Committed ${event.wall_time}`}>
                      {event.payload.replay ? `${event.payload.replay.solar_time} solar` : `${event.farm_time.slice(11, 16)} civil`}
                    </time>
                  </>) : (<>
                    <div>
                      <span>{event.payload.context === 'simulation_capture' ? 'Field Ops capture inspection' : eventLabels[event.kind]}</span>
                      <small> · {event.payload.context === 'simulation_capture' ? event.payload.capture_id.slice(-8) : event.payload.fixture_id} · {event.payload.status.replace('_', ' ')}</small>
                    </div>
                    <time dateTime={event.wall_time} title="Wall time">{new Date(event.wall_time).toLocaleTimeString()}</time>
                  </>)}
                </li>
              ))}
            </ol>
          </>
        )}
      </div>
    </section>
  );
}
