from .case_contracts import CaseEvidence, CaseHold, CaseSummary, Hypothesis


# These hypotheses represent deterministic screening and need specialist validation.
HYPOTHESES = {
    "equipment": ("Localized output reduction", "Compare aligned output and operating state with unaffected electrical peers."),
    "reference": ("Irradiance reference disagreement", "Compare aligned POA and transposed GHI across a comparable clear interval."),
    "telemetry": ("Interruption in measurement coverage", "Compare sensor timestamps with current independent measurements."),
    "meter": ("Disagreement at the export measurement boundary", "Compare synchronized inverter and meter totals with controller state."),
    "weather": ("Irradiance-driven production change", "Compare normalized output and contradictory alarms across the affected blocks."),
}


def initial_hypothesis(case: CaseSummary, evidence: list[CaseEvidence]) -> Hypothesis:
    cause, next_test = HYPOTHESES[case.category]
    contradictions = [
        item.id for item in evidence if case.category == "weather" and item.rule in ("alarm", "weather_residual")
    ]
    return Hypothesis(
        id=f"{case.id}:initial", cause=cause, asset_id=case.asset_id,
        state="inconclusive" if case.evidence_quality == "inconclusive" else "proposed",
        evidence_for=[item.id for item in evidence if item.rule != "operator_request" and item.id not in contradictions],
        evidence_against=contradictions,
        limitations=["Deterministic screening at the instrumented scope. Cause requires diagnostic assessment."],
        next_discriminating_test=next_test, author_id="detector", revision=1,
    )


def evidence_hold(case: CaseSummary, evidence: list[CaseEvidence]) -> CaseHold | None:
    if not any(item.quality in ("inconclusive", "missing", "stale", "incomplete") for item in evidence):
        return None
    return CaseHold(
        id=f"{case.id}:trusted-evidence", actor_id="detector", causation_id=case.causation_id,
        reason="Required readings are unavailable, stale or inconclusive.",
        clearing_condition="A diagnostic assessment corroborates the evidence at the affected scope.",
        applied_at=evidence[-1].farm_time,
    )
