import type { Asset, VsfDevice, VsfInverterRealtime, VsfStringReading } from './api';
import type { MapView } from './FarmMap';

// The platform reports no positions (scene_position is null), so the map draws a schematic: each
// string is one fixed-tilt row, an inverter is its strings in two columns, and the plant is a grid
// of inverters. Units match farmScene: 0.4 per module, 2.5 per row.
const STRING_WIDTH = 9.6;
const STRING_DEPTH = 2.75;
const STRING_COLUMNS = 2;
const COLUMN_GAP = 1;
const PAD = 0.5;
const INVERTER_GAP = 4;

type Rect = { x: number; y: number; width: number; height: number };

function asset(id: string, parent_id: string | null, kind: Asset['kind'], label: string, rect: Rect,
  ac_kw: number | null = null): Asset {
  return { id, parent_id, kind, label, position: { ...rect, row_id: null }, dc_kw: null, ac_kw };
}

function inverterSize(strings: number) {
  const rows = Math.max(1, Math.ceil(strings / STRING_COLUMNS));
  return {
    width: STRING_COLUMNS * STRING_WIDTH + (STRING_COLUMNS - 1) * COLUMN_GAP + PAD * 2,
    height: rows * STRING_DEPTH + PAD * 2,
  };
}

/** The short name of a string inside its inverter, for example "PV07" for "INV-09.PV07". */
export function stringName(stringId: string, inverterId: string) {
  return stringId.startsWith(`${inverterId}.`) ? stringId.slice(inverterId.length + 1) : stringId;
}

export type PlantLayout = { plant: Asset; inverters: Asset[] };

/** Lay the inverters out in a wide grid, about three columns for every row. */
export function plantLayout(plantId: string, plantName: string, devices: VsfDevice[]): PlantLayout {
  const sizes = devices.map((device) => inverterSize(device.string_count ?? STRING_COLUMNS));
  const cellWidth = Math.max(...sizes.map(({ width }) => width), 1);
  const cellHeight = Math.max(...sizes.map(({ height }) => height), 1);
  const rows = Math.max(1, Math.round(Math.sqrt(devices.length / 3)));
  const columns = Math.max(1, Math.ceil(devices.length / rows));
  const inverters = devices.map((device, index) => asset(device.device_id, plantId, 'inverter', device.name ?? device.device_id, {
    x: INVERTER_GAP + (index % columns) * (cellWidth + INVERTER_GAP),
    y: INVERTER_GAP + Math.floor(index / columns) * (cellHeight + INVERTER_GAP),
    width: sizes[index]!.width, height: sizes[index]!.height,
  }, device.rated_power_kw));
  const plant = asset(plantId, null, 'farm', plantName, {
    x: 0, y: 0,
    width: columns * (cellWidth + INVERTER_GAP) + INVERTER_GAP,
    height: Math.ceil(devices.length / columns) * (cellHeight + INVERTER_GAP) + INVERTER_GAP,
  });
  return { plant, inverters };
}

/** The strings of one inverter, in two columns inside its footprint. */
export function stringAssets(inverter: Asset, strings: VsfStringReading[]) {
  const rows = Math.max(1, Math.ceil(strings.length / STRING_COLUMNS));
  return strings.map((reading, index) => asset(reading.string_id, inverter.id, 'string',
    stringName(reading.string_id, inverter.id), {
      x: inverter.position.x + PAD + Math.floor(index / rows) * (STRING_WIDTH + COLUMN_GAP),
      y: inverter.position.y + PAD + (index % rows) * STRING_DEPTH,
      width: STRING_WIDTH, height: STRING_DEPTH,
    }));
}

/** The map at the plant, at one inverter, or at one string among its inverter's strings. */
export function platformMapView(layout: PlantLayout, inverterId?: string, strings: VsfStringReading[] = [],
  stringId?: string): MapView {
  const inverter = layout.inverters.find(({ id }) => id === inverterId);
  if (!inverter) return { asset: layout.plant, ancestry: [], children: layout.inverters, map_peers: [] };
  const children = stringAssets(inverter, strings);
  const current = children.find(({ id }) => id === stringId);
  return current
    ? { asset: current, ancestry: [layout.plant, inverter], children: [], map_peers: children }
    : { asset: inverter, ancestry: [layout.plant], children, map_peers: [] };
}

const lowStatuses = new Set(['low', 'zero']);

/** Inverters that are offline or report low strings, and strings the platform marks low or zero. */
export function platformAttention(readings: VsfInverterRealtime[], strings: VsfStringReading[]) {
  const attention: Record<string, string> = {};
  for (const reading of readings) {
    const low = (reading.strings_summary?.low ?? 0) + (reading.strings_summary?.zero ?? 0);
    if (reading.online === false) attention[reading.device_id] = 'offline';
    else if (low > 0) attention[reading.device_id] = `${low} ${low === 1 ? 'string' : 'strings'} low`;
  }
  for (const reading of strings) {
    if (reading.status && lowStatuses.has(reading.status)) attention[reading.string_id] = reading.status;
  }
  return attention;
}
