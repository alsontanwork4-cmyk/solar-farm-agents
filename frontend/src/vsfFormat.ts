/**
 * Formatters for platform values. The platform reports null when a value is unknown (manual §1.5),
 * so every formatter here renders null, undefined or a non-finite number as "unknown", never as 0.
 */

export const UNKNOWN = 'unknown';

type Maybe<T> = T | null | undefined;

const known = (value: Maybe<number>): value is number => typeof value === 'number' && Number.isFinite(value);

export function formatNumber(value: Maybe<number>, digits = 1) {
  return known(value) ? value.toLocaleString('en-US', { maximumFractionDigits: digits }) : UNKNOWN;
}

/** A measurement with its unit, for example "110 kW"; unknown carries no unit. */
export function formatMeasure(value: Maybe<number>, unit: string, digits = 1) {
  return known(value) ? `${formatNumber(value, digits)} ${unit}` : UNKNOWN;
}

/** Power in kW, switching to MW from 1 000 kW. */
export function formatPower(kw: Maybe<number>) {
  if (!known(kw)) return UNKNOWN;
  return Math.abs(kw) >= 1000 ? formatMeasure(kw / 1000, 'MW', 2) : formatMeasure(kw, 'kW');
}

/** A ratio such as baseline_ratio (1.0 = as expected) as a whole percentage, for example "80 %". */
export function formatRatio(ratio: Maybe<number>) {
  return known(ratio) ? `${Math.round(ratio * 100)} %` : UNKNOWN;
}

const currencySymbols: Record<string, string> = { MYR: 'RM' };

/** Money in the plant's currency; the platform reports Malaysian ringgit as MYR, shown as RM. */
export function formatMoney(value: Maybe<number>, currency: Maybe<string>) {
  if (!known(value)) return UNKNOWN;
  const amount = value.toLocaleString('en-US', { minimumFractionDigits: 2, maximumFractionDigits: 2 });
  return currency ? `${currencySymbols[currency] ?? currency} ${amount}` : amount;
}

export function formatCount(value: Maybe<number>) {
  return known(value) ? value.toLocaleString('en-US') : UNKNOWN;
}

export function formatYesNo(value: Maybe<boolean>) {
  return typeof value === 'boolean' ? (value ? 'Yes' : 'No') : UNKNOWN;
}

/** A platform state name such as grid_connected, as words: "Grid connected". */
export function formatState(value: Maybe<string>) {
  if (!value) return UNKNOWN;
  const words = value.replaceAll('_', ' ');
  return words.charAt(0).toUpperCase() + words.slice(1);
}

const zones: Record<string, string> = { '+08:00': 'MYT' };
const months = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];

/**
 * A platform time ("2026-11-29T10:30:00+08:00") in the plant's own offset, never the browser's:
 * { time: "10:30", date: "29 Nov 2026", zone: "MYT", minutes: 630 }. Undefined when unknown.
 */
export function platformTime(value: Maybe<string>) {
  const match = value?.match(/^(\d{4})-(\d{2})-(\d{2})T(\d{2}):(\d{2})(?::\d{2}(?:\.\d+)?)?(Z|[+-]\d{2}:\d{2})$/);
  if (!match) return undefined;
  const [, year, month, day, hours, mins, offset] = match as unknown as string[];
  return {
    time: `${hours}:${mins}`,
    date: `${Number(day)} ${months[Number(month) - 1]} ${year}`,
    zone: offset === 'Z' ? 'UTC' : zones[offset!] ?? `UTC${offset}`,
    minutes: Number(hours) * 60 + Number(mins),
  };
}

/** "10:30 MYT · 29 Nov 2026", or unknown. */
export function formatPlatformTime(value: Maybe<string>) {
  const at = platformTime(value);
  return at ? `${at.time} ${at.zone} · ${at.date}` : UNKNOWN;
}
