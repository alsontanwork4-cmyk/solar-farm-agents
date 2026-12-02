"""Deterministic checks over public replay observations and installed topology."""

from dataclasses import dataclass

from pydantic import BaseModel, Field

from .case_contracts import CaseCategory, CaseEvidence, DetectionRule, FarmProduction, MeterReconciliation, SampleLink, WeatherProgress
from .contracts import Observation

RULES_VERSION = "proposed-demo-d3-v2"
REFERENCE_VERSION = "bounded-nameplate-v2"
# Proposed demo rules, independent of the simulator's equipment coefficients.
MIN_POA = 300
MIN_CAPACITY_FRACTION = 0.10
POWER_FLOOR_KW = 1.0
LOSS_FRACTION = 0.10
LOSS_HITS = 3
WINDOW_SIZE = 5
NAMEPLATE_AC_RATIO = 0.91


class DetectorMemory(BaseModel):
    weather: WeatherProgress | None = None
    recent_production: list[FarmProduction] = Field(default_factory=list)
    recent_drops: list[CaseEvidence] = Field(default_factory=list)
    meter: MeterReconciliation | None = None
    gaps: dict[str, list[CaseEvidence]] = Field(default_factory=dict)
    windows: dict[str, list[CaseEvidence | None]] = Field(default_factory=dict)

    def persistent(
        self, asset_id: str, rule: DetectionRule, finding: CaseEvidence | None,
        *, hits: int = LOSS_HITS, boundary: str | None = None,
    ) -> list[CaseEvidence]:
        key = f"{asset_id}:{rule}:{boundary}" if boundary else f"{asset_id}:{rule}"
        window = self.windows.setdefault(key, [])
        window.append(finding)
        del window[:-WINDOW_SIZE]
        positives = [item for item in window if item is not None]
        return positives if finding is not None and len(positives) >= hits else []


@dataclass(frozen=True)
class ElectricalTarget:
    asset_id: str
    block_id: str
    side: str
    dc_kw: float
    ac_kw: float


@dataclass(frozen=True)
class Candidate:
    asset_id: str
    category: CaseCategory
    evidence: list[CaseEvidence]
    weather_episode_id: str | None = None


def usable(sample: Observation) -> bool:
    return (
        sample.quality == "good" and sample.value is not None
        and sample.observed_at_farm is not None and sample.observed_at_farm == sample.scheduled_at_farm
    )


def number(sample: Observation) -> float | None:
    return float(sample.value) if usable(sample) and isinstance(sample.value, (float, int)) else None


def links(*samples: Observation, include_quality=False) -> list[SampleLink]:
    return [SampleLink(
        sample_id=s.id, observed_at=s.observed_at_farm, scheduled_at=s.scheduled_at_farm,
        **({'source_id': s.source_id, 'source_quality': s.quality, 'arrived_at': s.arrived_at,
            'interval_start': s.interval_start_farm} if include_quality else {}),
    ) for s in samples]
