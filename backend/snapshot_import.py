"""Bounded parsing and normalization of an operator-supplied snapshot."""

import csv
import io
import json
import math
import re
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from decimal import Decimal, DecimalException, localcontext
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from .connector_contracts import MAX_PREVIEW, MAX_RESOURCES, MAX_ROWS, ImportedObservation, PreviewIssue, SnapshotPreview

# Canonical units and (scale numerator, denominator, offset) by metric.
METRICS = {
    "power_ac": ("telemetry", "kW", {"W": (1, 1000, 0), "kW": (1, 1, 0), "MW": (1000, 1, 0)}),
    "energy_ac": ("telemetry", "kWh", {"Wh": (1, 1000, 0), "kWh": (1, 1, 0), "MWh": (1000, 1, 0)}),
    "voltage_dc": ("telemetry", "V", {"mV": (1, 1000, 0), "V": (1, 1, 0), "kV": (1000, 1, 0)}),
    "current_dc": ("telemetry", "A", {"mA": (1, 1000, 0), "A": (1, 1, 0)}),
    "irradiance": ("weather", "W/m²", {"W/m²": (1, 1, 0), "W/m2": (1, 1, 0), "kW/m²": (1000, 1, 0), "kW/m2": (1000, 1, 0)}),
    "temperature": ("weather", "°C", {"°C": (1, 1, 0), "°F": (5, 9, -32), "K": (1, 1, "-273.15")}),
    "wind_speed": ("weather", "m/s", {"m/s": (1, 1, 0), "km/h": (5, 18, 0), "mph": (44704, 100000, 0)}),
    "rainfall": ("weather", "mm", {"mm": (1, 1, 0), "in": (254, 10, 0)}),
}
TIME = re.compile(r"\d{4}-\d\d-\d\dT\d\d:\d\d(?::\d\d(?:\.\d{1,6})?)?(?:Z|[+-](?:[01]\d|2[0-3]):[0-5]\d)?")
NUMBER = re.compile(r"[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?")
MAPPED_FIELDS = ("asset", "measured_at", "captured_at", "value", "unit", "quality")
ASSET_KINDS = {
    "weather": {"weather_station", "farm", "block"},
    "power_ac": {"grid_meter", "farm", "block", "inverter"},
    "energy_ac": {"grid_meter", "farm", "block", "inverter"},
    "voltage_dc": {"inverter", "mppt", "string", "module"},
    "current_dc": {"inverter", "mppt", "string", "module"},
}


class SnapshotError(ValueError):
    def __init__(self, code, message):
        super().__init__(message)
        self.code = code


@dataclass(frozen=True)
class JSONNumber:
    token: str


def reject_json_constant(_token):
    raise SnapshotError("invalid_json_constant", "Replace NaN and infinities with valid JSON values before testing again.")


def representable_float(quantity):
    value = float(quantity)
    if not math.isfinite(value) or (value == 0 and not quantity.is_zero()):
        raise SnapshotError("unrepresentable_value", "Supply a reading whose original and converted values fit the numeric range.")
    return value


def reading_values(raw, conversion):
    token = raw.token if isinstance(raw, JSONNumber) else raw
    if not isinstance(token, str) or not NUMBER.fullmatch(token):
        raise SnapshotError("invalid_value", "Use a finite decimal value or an empty value for a missing reading.")
    numerator, denominator, offset = conversion
    try:
        quantity = Decimal(token)
        original = representable_float(quantity)
        with localcontext() as context:
            context.prec = max(34, len(quantity.as_tuple().digits) + 18)
            converted = (quantity + Decimal(offset)) * numerator / denominator
        return original, representable_float(converted)
    except (DecimalException, OverflowError) as exc:
        raise SnapshotError("unrepresentable_value", "Supply a reading whose original and converted values fit the numeric range.") from exc


def time_value(raw, zone):
    if not isinstance(raw, str) or not TIME.fullmatch(raw) or raw.endswith("-00:00"):
        raise SnapshotError("invalid_timestamp", "Use ISO 8601 date/time with a known offset or mapped IANA zone.")
    try:
        value = datetime.fromisoformat(raw)
        # Validate explicit offsets without silently resolving a conflicting zone.
        if value.tzinfo is not None:
            if zone and value.astimezone(zone).utcoffset() != value.utcoffset():
                raise SnapshotError("timezone_conflict", "The timestamp offset conflicts with the mapped time zone.")
            return value.astimezone(UTC)
        if zone is None:
            raise SnapshotError("timezone_required", "Supply an explicit timestamp offset or map an IANA time zone.")
        candidates = set()
        for fold in (0, 1):
            utc = value.replace(tzinfo=zone, fold=fold).astimezone(UTC)
            if utc.astimezone(zone).replace(tzinfo=None) == value:
                candidates.add(utc)
        if len(candidates) != 1:
            raise SnapshotError("ambiguous_timestamp", "Use a timestamp with an explicit offset for a DST overlap or gap.")
        return candidates.pop()
    except SnapshotError:
        raise
    except (ValueError, OverflowError) as exc:
        raise SnapshotError("invalid_timestamp", "Supply an ISO 8601 timestamp in the supported date range.") from exc


def time_zone(name):
    if name is None:
        return None
    try:
        if name == "UTC" or "/" in name:
            return ZoneInfo(name)
    except (ZoneInfoNotFoundError, ValueError):
        pass
    raise SnapshotError("invalid_timezone", "Use UTC or an IANA area/location, such as Asia/Kuala_Lumpur.")


def unique_pairs(pairs):
    record = {}
    for key, value in pairs:
        if key in record:
            raise SnapshotError("duplicate_columns", "Rename duplicate JSON keys before testing again.")
        record[key] = value
    return record


def read_rows(payload, format, columns):
    try:
        raw = payload.decode("utf-8-sig")
        if format == "json":
            rows = json.loads(raw, object_pairs_hook=unique_pairs, parse_int=JSONNumber,
                              parse_float=JSONNumber, parse_constant=reject_json_constant)
            if not isinstance(rows, list):
                raise SnapshotError("invalid_file", "Upload a JSON array of row objects.")
            if len(rows) > MAX_ROWS:
                raise SnapshotError("row_limit", f"Upload at most {MAX_ROWS} data rows per snapshot.")
            return rows
        reader = csv.reader(io.StringIO(raw, newline=""), strict=True)
        headers = next(reader, [])
        if len(set(headers)) != len(headers):
            raise SnapshotError("duplicate_columns", "Rename duplicate CSV headers before testing again.")
        if not set(columns) <= set(headers):
            raise SnapshotError("missing_columns", "The CSV header must contain every mapped column.")
        rows = []
        for fields in reader:
            if len(rows) == MAX_ROWS:
                raise SnapshotError("row_limit", f"Upload at most {MAX_ROWS} data rows per snapshot.")
            rows.append(dict(zip(headers, fields, strict=True)) if len(fields) == len(headers) else None)
        return rows
    except SnapshotError:
        raise
    except (UnicodeError, ValueError, RecursionError, csv.Error) as exc:
        raise SnapshotError("invalid_file", "Upload a well-formed UTF-8 CSV or JSON file in the configured format.") from exc


def normalize_row(row, index, source, config, zone, assets, now):
    mapping = config.mapping
    columns = [getattr(mapping, field) for field in MAPPED_FIELDS if getattr(mapping, field) is not None]
    if not isinstance(row, dict) or not set(columns) <= row.keys():
        raise SnapshotError("invalid_row", "Supply every mapped column and match the file header width.")
    asset_key = row[mapping.asset]
    asset_id = mapping.asset_ids.get(asset_key, asset_key) if isinstance(asset_key, str) else None
    category, canonical, conversions = METRICS[mapping.metric]
    kinds = ASSET_KINDS["weather"] if category == "weather" else ASSET_KINDS[mapping.metric]
    if asset_id not in assets or assets[asset_id] not in kinds:
        raise SnapshotError("invalid_asset", "Map this row to a known farm asset that supports the selected metric.")
    original_unit = row[mapping.unit]
    if not isinstance(original_unit, str) or original_unit not in conversions:
        raise SnapshotError("invalid_unit", f"Select a supported {mapping.metric} unit: {', '.join(conversions)}.")
    measured_raw = row[mapping.measured_at]
    captured_raw = row[mapping.captured_at] if mapping.captured_at else None
    measured = time_value(measured_raw, zone)
    captured = time_value(captured_raw, zone) if captured_raw not in (None, "") else None
    if captured and captured < measured:
        raise SnapshotError("invalid_capture", "Capture time must equal or follow measurement time.")
    try:
        fresh_until = measured + timedelta(seconds=mapping.max_age_seconds)
    except OverflowError as exc:
        raise SnapshotError("invalid_timestamp", "The configured freshness interval exceeds the supported date range.") from exc
    reported = row[mapping.quality] if mapping.quality else None
    if reported not in (None, "", "good", "missing", "stale"):
        raise SnapshotError("invalid_quality", "Map quality as good, missing, stale or leave it blank.")
    raw = row[mapping.value]
    value = original = None
    if raw not in (None, ""):
        if reported == "missing":
            raise SnapshotError("invalid_value", "Leave readings marked missing empty.")
        original, value = reading_values(raw, conversions[original_unit])
    elif reported in ("good", "stale"):
        raise SnapshotError("invalid_quality", "Mark an empty reading missing or leave its quality blank.")
    quality = "missing" if value is None else "stale" if reported == "stale" or now >= fresh_until else "good"
    revision = source["configuration_revision"]
    return ImportedObservation(
        id=f"{source['id']}-r{revision}-{index}", source_id=source["id"], source_name=config.name,
        configuration_revision=revision, row=index, asset_id=asset_id, metric=mapping.metric,
        value=value, unit=canonical, original_value=original, original_unit=original_unit, provenance=config.provenance,
        source_reference=config.source_reference, quality=quality, reported_quality=reported or None,
        measured_at=measured, measured_at_original=measured_raw, captured_at=captured,
        captured_at_original=captured_raw or None, timezone=mapping.timezone, retrieved_at=now, fresh_until=fresh_until,
    )


def preview(payload, source, config, assets, now):
    observations, issues = [], []
    issue_count, row_count = 0, 0
    mapping = config.mapping
    columns = [getattr(mapping, field) for field in MAPPED_FIELDS if getattr(mapping, field) is not None]
    try:
        zone = time_zone(mapping.timezone)
        if len(set(columns)) != len(columns):
            raise SnapshotError("ambiguous_mapping", "Map each field to a different column.")
        if METRICS[mapping.metric][0] != config.kind:
            raise SnapshotError("metric_mismatch", "Select a metric supported by this connector type.")
        if any(asset_id not in assets for asset_id in mapping.asset_ids.values()):
            raise SnapshotError("invalid_asset", "Every alias must map to a known farm asset ID.")
        if any(alias in assets and alias != target for alias, target in mapping.asset_ids.items()):
            raise SnapshotError("ambiguous_mapping", "An alias cannot redirect a known farm asset ID.")
        rows = read_rows(payload, config.format, columns)
        if not rows:
            raise SnapshotError("empty_file", "Upload at least one data row.")
        row_count = len(rows)
        known_keys, discovered_assets = set(), set()
        for index, row in enumerate(rows, start=1):
            try:
                item = normalize_row(row, index, source, config, zone, assets, now)
                key = (item.asset_id, item.measured_at)
                if key in known_keys:
                    raise SnapshotError("duplicate_observation", "Keep one reading per asset and measurement time.")
                known_keys.add(key)
                discovered_assets.add(item.asset_id)
                observations.append(item)
            except SnapshotError as exc:
                issue_count += 1
                if len(issues) < MAX_PREVIEW:
                    issues.append(PreviewIssue(row=index, code=exc.code, detail=str(exc)))
    except SnapshotError as exc:
        issue_count += 1
        issues.append(PreviewIssue(code=exc.code, detail=str(exc)))
        discovered_assets = set()
    if len(discovered_assets) > MAX_RESOURCES:
        issue_count += 1
        if len(issues) < MAX_PREVIEW:
            issues.append(PreviewIssue(code="asset_limit", detail=f"Upload at most {MAX_RESOURCES} distinct assets."))
    return SnapshotPreview(
        revision=source["revision"] + 1, configuration_revision=source["configuration_revision"], tested_at=now,
        passed=not issue_count, row_count=row_count, issue_count=issue_count, issues=issues,
        observations=observations[:MAX_PREVIEW], discovered_assets=sorted(discovered_assets)[:MAX_RESOURCES],
    ), observations if not issue_count else []
