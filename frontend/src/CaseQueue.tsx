import { ClipboardList, CloudSun } from 'lucide-react';
import { useState } from 'react';
import type { ReactNode } from 'react';
import { investigateProductionDrop } from './api';
import type { CaseQueueData, CaseSummary, ReplayClock } from './api';
import { caseStages, evidenceQuality } from './caseLabels';
import { assetHref } from './FarmMap';

export function CaseQueue({ queue, selected, persona, operator, clock, connected, selectCase, error, portfolio }: {
  queue: CaseQueueData | undefined;
  selected: string | undefined;
  persona: string;
  operator: boolean;
  clock: ReplayClock;
  connected: boolean;
  selectCase: (caseItem: CaseSummary) => void;
  error: string | undefined;
  portfolio?: ReactNode;
}) {
  const [pending, setPending] = useState<string>();
  const [requestError, setRequestError] = useState<string>();
  const report = queue?.meter_reconciliation;

  async function requestInvestigation(episodeId: string) {
    if (pending) return;
    const commandId = `investigate:${episodeId}`;
    setPending(episodeId);
    setRequestError(undefined);
    try {
      selectCase(await investigateProductionDrop(persona, clock, episodeId, commandId));
    } catch (reason) {
      setRequestError(reason instanceof Error ? reason.message : 'Could not request the investigation.');
    } finally {
      setPending(undefined);
    }
  }

  return (
    <section className="card case-queue" id="case-queue" aria-labelledby="case-queue-title">
      <div className="section-top">
        <div className="section-title"><ClipboardList size={18} /><h2 id="case-queue-title">Case queue</h2></div>
        {queue && <span className="quiet-label">{queue.cases.length} {queue.cases.length === 1 ? 'case' : 'cases'}</span>}
      </div>
      {portfolio}
      <div className="queue-body">
        {error && <p role="alert" className="case-problem">{error}</p>}
        {!queue && !error && <p className="timeline-empty">Loading cases…</p>}
        {queue?.cases.length === 0 && <p className="timeline-empty">No cases have been opened.</p>}
        {!!queue?.cases.length && <ul className="case-list">
          {queue.cases.map((caseItem) => (
            <li key={caseItem.id}>
              <a className="case-link" href={assetHref(caseItem.asset_id, caseItem.id)}
                aria-current={selected === caseItem.id ? 'true' : undefined}>
                <strong>{caseItem.title} <small>{caseItem.asset_id}</small></strong>
                <span>{caseItem.asset_path.slice(1).join(' › ') || caseItem.asset_path[0]}</span>
                <span className="case-row-status">
                  <span className="case-stage">{caseStages[caseItem.stage]}</span>
                  <span>{evidenceQuality[caseItem.evidence_quality]}</span>
                </span>
              </a>
            </li>
          ))}
        </ul>}
        {!!queue?.weather_episodes.length && <div className="weather-list">
          <h3><CloudSun size={16} /> Production drops</h3>
          {queue.weather_episodes.map((episode) => (
            <div className="weather-episode" key={episode.id}>
              <div><time dateTime={episode.started_at}>{episode.started_at.slice(11, 16)} civil</time>
                <span>{episode.affected_blocks.join(' · ')}</span>
              </div>
              <p>{{
                consistent: 'Consistent with irradiance',
                inconclusive: 'Irradiance evidence inconclusive',
                unexplained: 'Contradictory production evidence',
              }[episode.explanation]}</p>
              {!episode.case_id && operator && <button type="button" className="case-command"
                onClick={() => void requestInvestigation(episode.id)} disabled={!connected || !!pending}>
                {pending === episode.id ? 'Requesting investigation…' : 'Investigate this production drop'}
              </button>}
            </div>
          ))}
          {requestError && <p role="alert" className="case-problem">{requestError}</p>}
        </div>}
        {report && <p className="meter-coverage">
          Export coverage <strong>{report.covered_inverters}/{report.total_inverters}</strong> inverters
          {report.state === 'incomplete' && ' · Incomplete'}
          {report.state === 'discrepant' && ' · Discrepancy'}
          {report.state === 'incomplete' && <> · {report.measured_export_kw == null ? 'Grid export unavailable'
            : `${report.measured_export_kw.toFixed(1)} kW measured grid export`}</>}
        </p>}
      </div>
    </section>
  );
}
