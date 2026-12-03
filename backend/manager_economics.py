"""Versioned simulated export counterfactuals on a common farm-time axis."""

from itertools import pairwise
from math import isfinite
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

ESTIMATE_VERSION = "export-counterfactual-v3"
RECONSIDER_MINUTES = 24 * 60
CLEANING_HOURS = 30 * 24
SERVICE_HOURS = 90 * 24
EXPORT_VALUE_USD = 0.10
EFFECT_SENSITIVITY = (0.5, 1.0, 1.25)


class NumericalInput(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False, frozen=True)


class InverterRecovery(NumericalInput):
    baseline_kw: float = Field(ge=0)
    cap_kw: float = Field(ge=0)
    loss_kw: float = Field(ge=0)


class Hour(NumericalInput):
    available_kw: float | None = Field(ge=0)
    recoverable_kw: float | None = Field(ge=0)
    inverter_kw: float | None = Field(ge=0)
    export_kw: float | None = Field(ge=0)
    curtailment_kw: float | None = Field(ge=0)
    target_export_contribution_kw: float | None = Field(default=None, ge=0)
    inverter_recovery: tuple[InverterRecovery, ...] = ()


class Rain(NumericalInput):
    hour: float = Field(ge=0)
    cleaning_fraction: tuple[float, float, float]

    @model_validator(mode="after")
    def ordered_sensitivity(self):
        low, central, high = self.cleaning_fraction
        if not 0 <= low <= central <= high <= 1:
            raise ValueError("Rain cleaning fractions must be ordered and within 0–1.")
        return self


class Action(NumericalInput):
    id: str
    kind: Literal["inspection", "cleaning", "service"]
    delay_hours: float | None = Field(default=0, ge=0)
    work_hours: float = Field(default=0, ge=0)
    benefit_hours: int = Field(ge=0, le=SERVICE_HOURS)
    downtime_hours: float | None = Field(ge=0)
    offline_fraction: float = Field(default=1, ge=0, le=1)
    offline_inverter: bool = False
    intervention_usd: float | None = Field(ge=0)
    setup_usd: float | None = Field(ge=0)
    travel_usd: float | None = Field(ge=0)
    decay_to: float = Field(default=1, ge=0, le=1)
    effect: tuple[float, float, float] = (1, 1, 1)
    missing_inputs: tuple[str, ...] = ()

    @model_validator(mode="after")
    def check_bounds(self):
        low, central, high = self.effect
        if not 0 <= low <= central <= high or not isfinite(high):
            raise ValueError("Effect multipliers must be finite, nonnegative and ordered.")
        if self.kind == "cleaning" and self.benefit_hours > CLEANING_HOURS:
            raise ValueError("Cleaning is bounded to 30 days.")
        if self.kind == "inspection" and self.benefit_hours:
            raise ValueError("Inspection produces evidence and has no production benefit.")
        return self


class OptionEstimate(NumericalInput):
    id: str
    missing_fields: tuple[str, ...] = ()
    physical_recovery_kwh: float | None = None
    recoverable_export_kwh: float | None = None
    downtime_export_kwh: float | None = None
    downtime_cost_usd: float | None = None
    export_value_usd: float | None = None
    future_cost_usd: float | None = None
    net_usd: float | None = None
    net_range_usd: tuple[float, float] | None = None
    rain_sensitivity_usd: tuple[float, float] | None = None
    break_even_hour: float | None = None


class Comparison(NumericalInput):
    version: str = ESTIMATE_VERSION
    horizon_hours: int
    incurred_usd: float
    options: tuple[OptionEstimate, ...]


def _export(hour, available):
    return min(available, hour.inverter_kw, hour.export_kw, hour.curtailment_kw)


def _inverter_gain(hour, effect):
    if not hour.inverter_recovery:
        return hour.recoverable_kw * effect
    return sum(min(inverter.loss_kw * effect, max(0, inverter.cap_kw - inverter.baseline_kw))
               for inverter in hour.inverter_recovery)


def _timeline(horizon, action, rain):
    work_start = action.delay_hours
    offline_end = work_start + action.downtime_hours
    work_end = work_start + max(action.work_hours, action.downtime_hours)
    benefit_end = work_end + action.benefit_hours
    cuts = set(range(horizon + 1)) | {work_start, offline_end, work_end, benefit_end}
    cuts.update(item.hour for item in rain)
    return sorted(cut for cut in cuts if 0 <= cut <= horizon)


def _evaluate(profile, action, horizon, price, rain, effect_index, *, rain_index):
    cost = action.intervention_usd + action.setup_usd + action.travel_usd if action.delay_hours < horizon else 0
    physical = recovered = downtime = value = 0.0
    break_even = None
    offline_end = action.delay_hours + action.downtime_hours
    work_end = action.delay_hours + max(action.work_hours, action.downtime_hours)
    cuts = _timeline(horizon, action, rain)
    rain_residual = 1.0
    rainfall = iter(sorted(rain, key=lambda event: event.hour) if action.kind == "cleaning" else ())
    event = next(rainfall, None)
    for start, end in pairwise(cuts):
        duration = end - start
        hour = profile[int(start) % len(profile)]
        while event is not None and event.hour <= start:
            rain_residual *= 1 - event.cleaning_fraction[rain_index]
            event = next(rainfall, None)
        # Each branch starts from the same soil loss. Natural rain improves
        # the waiting branch too, before either branch crosses an export cap.
        available = hour.available_kw
        if rain_residual < 1:
            available += _inverter_gain(hour, 1 - rain_residual)
        base = _export(hour, available)
        if action.delay_hours <= start < offline_end:
            offline = (hour.target_export_contribution_kw if action.offline_inverter
                       else available * action.offline_fraction)
            lost = base - _export(hour, max(0, available - offline))
            downtime += lost * duration
            value -= lost * duration * price
        elif work_end <= start < work_end + action.benefit_hours:
            age = (start + end) / 2 - work_end
            remaining = 1 - (1 - action.decay_to) * age / action.benefit_hours
            effect = action.effect[effect_index] * remaining * rain_residual
            physical += hour.recoverable_kw * effect * duration
            joint = hour.available_kw + _inverter_gain(hour, 1 - rain_residual + effect)
            extra = (_export(hour, joint) - base) * duration
            recovered += extra
            delta = extra * price
            if break_even is None and delta > 0 and value + delta >= cost:
                break_even = start + duration * max(0, cost - value) / delta
            value += delta
    return physical, recovered, downtime, recovered * price, cost, value - cost, break_even


def compare(*, profile: list[Hour], actions: list[Action], horizon_hours: int,
            price_usd_per_kwh: float | None, incurred_usd: float,
            rain: tuple[Rain, ...] = (), action_profiles: dict[str, list[Hour]] | None = None) -> Comparison:
    if not 1 <= horizon_hours <= SERVICE_HOURS or not isfinite(incurred_usd) or incurred_usd < 0:
        raise ValueError("Require a bounded decision horizon and a finite incurred cost.")
    if price_usd_per_kwh is not None and (not isfinite(price_usd_per_kwh) or price_usd_per_kwh < 0):
        raise ValueError("Export price must be finite and nonnegative.")
    options = [OptionEstimate(
        id="wait", physical_recovery_kwh=0, recoverable_export_kwh=0, downtime_export_kwh=0, downtime_cost_usd=0,
        export_value_usd=0, future_cost_usd=0, net_usd=0, net_range_usd=(0, 0), break_even_hour=0,
    )]
    for action in actions:
        projected = action_profiles.get(action.id, profile) if action_profiles else profile
        missing = set(action.missing_inputs)
        needs_power = bool(action.benefit_hours or action.downtime_hours)
        if needs_power and not projected:
            missing.add("qualified_export_profile")
        if needs_power:
            required = {"available_kw", "inverter_kw", "export_kw", "curtailment_kw"}
            if action.benefit_hours or action.kind == "cleaning":
                required.add("recoverable_kw")
            if action.offline_inverter:
                required.add("target_export_contribution_kw")
            missing.update(key for hour in projected for key in required if getattr(hour, key) is None)
        cost_inputs = ("intervention_usd", "setup_usd", "travel_usd")
        missing.update(key for key in (*cost_inputs, "delay_hours", "downtime_hours") if getattr(action, key) is None)
        if needs_power and price_usd_per_kwh is None:
            missing.add("price_usd_per_kwh")
        costs = [getattr(action, key) for key in cost_inputs]
        future_cost = None if None in costs else sum(costs)
        if missing:
            options.append(OptionEstimate(id=action.id, missing_fields=tuple(sorted(missing)), future_cost_usd=future_cost))
            continue
        if not needs_power:
            if action.delay_hours >= horizon_hours:
                future_cost = 0
            options.append(OptionEstimate(
                id=action.id, physical_recovery_kwh=0, recoverable_export_kwh=0, downtime_export_kwh=0,
                downtime_cost_usd=0, export_value_usd=0, future_cost_usd=future_cost, net_usd=-future_cost,
                net_range_usd=(-future_cost, -future_cost), break_even_hour=0 if not future_cost else None,
            ))
            continue
        rain_bands = range(3) if rain and action.kind == "cleaning" else (1,)
        scenarios = {
            (effect_band, rain_band): _evaluate(
                projected, action, horizon_hours, price_usd_per_kwh, rain, effect_band, rain_index=rain_band,
            )
            for effect_band in range(3) for rain_band in rain_bands
        }
        central = scenarios[1, 1]
        physical, recovered, downtime, value, cost, net, break_even = central
        net_values = [result[5] for result in scenarios.values()]
        rain_values = [scenarios[1, index][5] for index in rain_bands]
        options.append(OptionEstimate(
            id=action.id, physical_recovery_kwh=physical, recoverable_export_kwh=recovered,
            downtime_export_kwh=downtime, downtime_cost_usd=downtime * price_usd_per_kwh,
            export_value_usd=value, future_cost_usd=cost,
            net_usd=net, net_range_usd=(min(net_values), max(net_values)),
            rain_sensitivity_usd=(min(rain_values), max(rain_values)) if len(rain_bands) > 1 else None,
            break_even_hour=break_even,
        ))
    version = "export-counterfactual-v4-scoped-cleaning" if action_profiles else ESTIMATE_VERSION
    return Comparison(version=version, horizon_hours=horizon_hours, incurred_usd=incurred_usd, options=tuple(options))
