"""Case-scoped tools for Platform preregistration."""

from .recovery_contracts import RecoveryDraft, RecoveryObservation, RecoverySource
from .recovery_store import in_scope, read_model, records, register
from .replay import read_clock, site_for_replay
from .sensor_observations import SENSOR_MEASUREMENT

GET_RECOVERY_INPUTS = "get_recovery_inputs"
REGISTER_RECOVERY = "register_recovery_contract"
RECOVERY_OPERATIONS = {
    GET_RECOVERY_INPUTS: "Read available case-scoped recovery source IDs, boundaries and committed farm-time spans.",
    REGISTER_RECOVERY: "Preregister affected-scope verification criteria from committed recovery sources before service.",
}


def source_menu(db, scope):
    sources = [read_model(RecoverySource, row["record"]) for row in db.execute(
        "SELECT record FROM recovery_sources WHERE run_id = ? ORDER BY id", (scope.run_id,),
    )]
    scoped = [source for source in sources if source.kind != "unaffected_peer" and source.measurement != SENSOR_MEASUREMENT
              and in_scope(db, scope.asset_id, source.asset_id)]
    measurements = {(source.measurement, source.calibration) for source in scoped}
    peers = [source for source in sources if source.kind == "unaffected_peer"
             and not in_scope(db, scope.asset_id, source.asset_id)
             and (source.measurement, source.calibration) in measurements]
    return (scoped + peers)[:18]


def read_inputs(db, scope, criteria):
    available = []
    for source in source_menu(db, scope):
        minutes = [read_model(RecoveryObservation, row["record"]).farm_time for row in db.execute(
            "SELECT record FROM recovery_samples WHERE run_id = ? AND source_id = ?", (scope.run_id, source.id),
        )]
        available.append({
            **source.model_dump(mode="json"), "observed_from": min(minutes).isoformat() if minutes else None,
            "observed_through": max(minutes).isoformat() if minutes else None, "committed_samples": len(minutes),
        })
    versions = records(db, scope.case_id)
    return {
        "affected_case_asset": scope.asset_id, "sources": available, "criteria": criteria.model_dump(mode="json"),
        "current_contract_id": versions[-1].contract.id if versions else None,
    }


def register_proposal(db, scope, case, criteria, proposal: RecoveryDraft):
    clock = read_clock(db, site_for_replay(db))
    contract = register(db, clock, case, proposal, criteria, registration_task_id=scope.task_id).contract
    return {
        "contract_id": contract.id, "version": contract.version, "asset_id": contract.draft.asset_id,
        "pi_ref": contract.pi_ref, "pi_before": contract.pi_before, "limitations": contract.limitations,
    }
