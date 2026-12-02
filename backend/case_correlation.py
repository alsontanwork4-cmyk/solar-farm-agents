from dataclasses import dataclass

from .case_contracts import CaseCategory, CaseStage

# Proposed demo allowance for nearby onset readings at the same measurement boundary.
ONSET_GAP_MINUTES = 5
CLOSED_STAGES = ("resolved", "closed_unresolved")


@dataclass(frozen=True)
class CaseEpisode:
    id: str
    run_id: str
    asset_id: str
    category: CaseCategory
    stage: CaseStage
    onset_tick: int
    last_tick: int
    budget_id: str


@dataclass(frozen=True)
class Correlation:
    attach_to: str | None = None
    recurrence_of: str | None = None
    budget_id: str | None = None


def correlate_episode(
    history: list[CaseEpisode], run_id: str, asset_id: str, category: CaseCategory,
    onset_tick: int, last_tick: int,
) -> Correlation:
    """Correlate at the observed electrical boundary, which excludes neighboring inverters."""
    boundary = sorted(
        (entry for entry in history
         if entry.run_id == run_id and entry.asset_id == asset_id and entry.category == category
         and entry.onset_tick <= last_tick),
        key=lambda entry: (entry.last_tick, entry.onset_tick), reverse=True,
    )
    if not boundary:
        return Correlation()

    for entry in boundary:
        if onset_tick <= entry.last_tick + ONSET_GAP_MINUTES:
            # Continued evidence after disposition retains the original, closed episode.
            return Correlation(attach_to=entry.id, budget_id=entry.budget_id)
    previous_closed = next((entry for entry in boundary if entry.stage in CLOSED_STAGES), None)
    return Correlation(recurrence_of=previous_closed.id if previous_closed else None, budget_id=boundary[0].budget_id)
