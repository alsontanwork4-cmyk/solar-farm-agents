import { useEffect, useMemo, useState } from 'react';
import { PlatformAssetDetails } from './AssetDetails';
import { ClockPanel } from './ClockPanel';
import { FarmMap } from './FarmMap';
import { Approvals } from './Approvals';
import { finalIncident } from './caseLabels';
import { PlatformHero } from './FarmHero';
import { PlatformIncidents, usePlatformIncidents } from './PlatformIncidents';
import { platformAttention, platformMapView, plantLayout } from './platformMap';
import { vsf, VsfError } from './api';
import type {
  VsfDevice, VsfEnvelope, VsfInverterRealtime, VsfPlant, VsfPlantStatus, VsfPlayback, VsfStringReading,
} from './api';
import type { PlatformStream } from './useWorkspaceEvents';

const NO_DEVICES: VsfDevice[] = [];
const problem = (reason: unknown, fallback: string) => reason instanceof Error ? reason.message : fallback;
const aborted = (reason: unknown) => reason instanceof DOMException && reason.name === 'AbortError';

/** Where the hash points on the platform: the plant, one inverter, or one string of an inverter. */
type Selection = { inverter?: string; string?: string; error?: string };

/**
 * The platform's plant, inverters and the selected inverter's strings. Metadata loads once; readings
 * reload whenever `revision` moves (platform events, throttled) or `retry` changes. Last good data stays
 * on screen when a refresh fails.
 */
function usePlatformFarm(persona: string, plantId: string, asset: string | undefined, revision: number, retry: number) {
  const [plant, setPlant] = useState<VsfPlant>();
  const [inverters, setInverters] = useState<VsfDevice[]>();
  const [status, setStatus] = useState<VsfEnvelope<VsfPlantStatus>>();
  const [playback, setPlayback] = useState<VsfPlayback | null>();
  const [readings, setReadings] = useState<VsfInverterRealtime[]>([]);
  const [selection, setSelection] = useState<Selection>({});
  const [strings, setStrings] = useState<{ inverter: string; items: VsfStringReading[] }>();
  const [stringsError, setStringsError] = useState<{ inverter: string; message: string }>();
  const [errors, setErrors] = useState<{ metadata?: string; readings?: string }>({});

  useEffect(() => {
    const controller = new AbortController();
    const { signal } = controller;
    Promise.all([vsf.plant(persona, plantId, signal), vsf.devices(persona, plantId, { type: 'inverter' }, signal)])
      .then(([plantReply, devices]) => {
        setPlant(plantReply.data);
        setInverters(devices.items);
        setErrors((current) => ({ ...current, metadata: undefined }));
      })
      .catch((reason: unknown) => {
        if (!aborted(reason)) setErrors((current) => ({ ...current, metadata: problem(reason, 'Could not load the plant.') }));
      });
    return () => controller.abort();
  }, [persona, plantId, retry]);

  useEffect(() => {
    const controller = new AbortController();
    const { signal } = controller;
    Promise.all([
      vsf.plantRealtime(persona, plantId, signal), vsf.inverterRealtime(persona, plantId, signal), vsf.status(persona, signal),
    ]).then(([plantStatus, inverterReadings, platform]) => {
      setStatus(plantStatus);
      setReadings(inverterReadings.data.items);
      setPlayback(platform.playback);
      setErrors((current) => ({ ...current, readings: undefined }));
    }).catch((reason: unknown) => {
      if (!aborted(reason)) setErrors((current) => ({ ...current, readings: problem(reason, 'Could not load plant readings.') }));
    });
    return () => controller.abort();
  }, [persona, plantId, revision, retry]);

  // Resolve the hash: an inverter in the list, a string by its device metadata, or the plant.
  useEffect(() => {
    if (!asset || asset === plantId) {
      setSelection({});
      return;
    }
    if (!inverters) return;
    if (inverters.some(({ device_id }) => device_id === asset)) {
      setSelection({ inverter: asset });
      return;
    }
    const controller = new AbortController();
    vsf.device(persona, asset, controller.signal).then(({ data }) => {
      const inverter = data.inverter_id ?? data.parent_id;
      setSelection(data.type === 'string' && inverter ? { inverter, string: asset }
        : { error: `${asset} is not an inverter or string of this plant.` });
    }).catch((reason: unknown) => {
      if (aborted(reason)) return;
      setSelection({ error: reason instanceof VsfError && reason.status === 404
        ? `${asset} is not a device of this plant.` : problem(reason, `Could not load ${asset}.`) });
    });
    return () => controller.abort();
  }, [persona, plantId, asset, inverters]);

  const inverter = selection.inverter;
  useEffect(() => {
    if (!inverter) return;
    const controller = new AbortController();
    vsf.strings(persona, inverter, controller.signal).then(({ data }) => {
      setStrings({ inverter, items: data.items });
      setStringsError(undefined);
    }).catch((reason: unknown) => {
      if (!aborted(reason)) setStringsError({ inverter, message: problem(reason, 'Could not load the strings.') });
    });
    return () => controller.abort();
  }, [persona, inverter, revision, retry]);

  return {
    plant, inverters, status, playback, readings, selection, errors,
    strings: strings?.inverter === inverter ? strings?.items : undefined,
    stringsError: stringsError?.inverter === inverter ? stringsError?.message : undefined,
  };
}

/** The farm overview on platform data: hero with plant card, schematic map, and inverter or string details. */
export function PlatformFarm({ persona, personaLabel, plantId, asset, stream, operator = false, onOpenIncidents }: {
  persona: string;
  personaLabel?: string;
  /** The operator persona gets the platform clock controls. */
  operator?: boolean;
  plantId: string;
  asset: string | undefined;
  stream: PlatformStream;
  /** Reports the platform's open (not resolved or closed) incident count, for the sidebar. */
  onOpenIncidents?: (count: number) => void;
}) {
  const [retry, setRetry] = useState(0);
  const farm = usePlatformFarm(persona, plantId, asset, stream.revision, retry);
  const { plant, selection, strings } = farm;
  const inverters = farm.inverters ?? NO_DEVICES;
  const plantName = plant?.name ?? plantId;
  const layout = useMemo(() => plantLayout(plantId, plantName, inverters), [plantId, plantName, inverters]);
  const view = platformMapView(layout, selection.inverter, strings ?? [], selection.string);
  const attention = useMemo(() => platformAttention(farm.readings, strings ?? []), [farm.readings, strings]);
  const current = inverters.find(({ device_id }) => device_id === selection.inverter);
  const error = farm.errors.metadata ?? farm.errors.readings;
  const incidents = usePlatformIncidents(persona, plantId, stream.revision);
  const openIncidents = incidents.incidents?.filter((item) => !finalIncident(item.status)).length;
  useEffect(() => {
    if (openIncidents !== undefined) onOpenIncidents?.(openIncidents);
  }, [openIncidents, onOpenIncidents]);

  return <>
    <PlatformHero plant={plant} status={farm.status?.data} playback={farm.playback} inverters={inverters.length}
      strings={plant?.device_counts?.string} events={stream.status} persona={personaLabel}
      map={(insets) => <FarmMap snapshot={view} attention={attention} schematic variant="hero" insets={insets} />} />
    <div className="farm-panels">
      <ClockPanel persona={persona} operator={operator} revision={stream.revision}
        changed={() => setRetry((value) => value + 1)} />
      {error && <div className="card error" role="alert">
        <p>{error}</p>
        <button type="button" onClick={() => setRetry((value) => value + 1)}>Retry</button>
      </div>}
      <PlatformAssetDetails plantId={plantId} plantName={plantName} inverters={inverters} readings={farm.readings}
        inverter={current} strings={strings} stringId={selection.string} stringsError={farm.stringsError}
        error={selection.error} />
      <div className="inspector-grid platform-work">
        <PlatformIncidents persona={persona} plantId={plantId} currency={plant?.currency} stream={stream} {...incidents} />
        <Approvals persona={persona} currency={plant?.currency} stream={stream} incidents={incidents.incidents} />
      </div>
    </div>
  </>;
}
