"""Trusted integration boundary for calibrated observations and service receipts."""

from .recovery_checks import REPAIR_CALIBRATIONS, electrical_return_evidence, is_return_observation_id
from .recovery_contracts import (
    ClosureGate, RecoveryCheck, RecoveryContract, RecoveryCriteria, RecoveryDraft, RecoveryObservation,
    RecoveryRecord, RecoveryServiceReceipt, RecoverySource, SupportedManagerDecision,
)
from .recovery_store import (
    RecoveryConflict, authorize_restoration, begin_non_fault, closure_gate, evaluate, get_contract, in_scope,
    record_return, recovery_event, register, require_case, source_by_id,
)
from .seed import FARM_ID
from .sensor_observations import SENSOR_MEASUREMENT


class RecoveryService:
    def __init__(self, replay, criteria=None):
        self.replay = replay
        self.criteria = RecoveryCriteria.model_validate(criteria) if criteria else RecoveryCriteria()

    def register(self, run_id: str, case_id: str, draft: RecoveryDraft) -> RecoveryRecord:
        """Trusted Platform command. The MCP adapter additionally verifies the active task scope."""
        def apply(db, clock):
            case = require_case(db, clock, run_id, case_id)
            return register(db, clock, case, RecoveryDraft.model_validate(draft), self.criteria)

        return self.replay.case_transaction(apply)

    def record_return(self, run_id: str, contract_id: str, receipt: RecoveryServiceReceipt) -> RecoveryRecord:
        receipt = RecoveryServiceReceipt.model_validate(receipt)
        return self.replay.case_transaction(lambda db, clock: record_return(db, clock, run_id, contract_id, receipt))

    def begin_non_fault(self, run_id: str, contract_id: str) -> RecoveryRecord:
        return self.replay.case_transaction(lambda db, clock: begin_non_fault(db, clock, run_id, contract_id))

    def authorize_restoration(self, run_id: str, contract_id: str, asset_id: str) -> RecoveryContract:
        return self.replay.case_transaction(lambda db, clock: authorize_restoration(db, clock, run_id, contract_id, asset_id))

    def ingest(
        self,
        run_id: str,
        *,
        sources: tuple[RecoverySource, ...] = (),
        observations: tuple[RecoveryObservation, ...] = (),
        checks: tuple[RecoveryCheck, ...] = (),
        contract_id: str | None = None,
    ) -> None:
        """Commit source records and telemetry as one batch, then evaluate a linked window once."""
        return self.replay.case_transaction(lambda db, clock: ingest(
            db, clock, run_id, sources=sources, observations=observations, checks=checks, contract_id=contract_id,
        ))

    def closure_gate(self, decision: SupportedManagerDecision) -> ClosureGate:
        """SOL-09 can call the same gate in its authorized Manager commit transaction."""
        decision = SupportedManagerDecision.model_validate(decision)
        return self.replay.case_transaction(lambda db, clock: closure_gate(db, clock, decision))


def insert_immutable(db, table, owner_column, owner, item, source_id=None):
    stored = db.execute(f"SELECT record FROM {table} WHERE {owner_column} = ? AND id = ?", (owner, item.id)).fetchone()
    if stored:
        if type(item).model_validate_json(stored["record"]) != item:
            raise RecoveryConflict("An immutable evidence ID was reused with different contents.")
        return False
    if source_id is None:
        db.execute(f"INSERT INTO {table} ({owner_column}, id, record) VALUES (?, ?, ?)",
                   (owner, item.id, item.model_dump_json()))
    else:
        db.execute("INSERT INTO recovery_samples VALUES (?, ?, ?, ?)", (owner, item.id, source_id, item.model_dump_json()))
    return True


def ingest(db, clock, run_id, *, sources=(), observations=(), checks=(), contract_id=None, rejected_minute=()):
    from .sensor_recovery import sensor_input

    if clock.run_id != run_id:
        raise RecoveryConflict("The recovery input belongs to a different replay.")
    if checks and contract_id is None:
        raise RecoveryConflict("Component checks require a verification contract.")
    committed_return = None
    electrical_window = False
    record = None
    if contract_id is not None:
        case, record, _ = get_contract(db, clock, run_id, contract_id, include_post=False)
        if record.window_start is None:
            raise RecoveryConflict("Post-service evidence requires an activated observation window.")
        electrical_window = (record.contract.draft.service_target is not None
                             and record.contract.draft.measurement != SENSOR_MEASUREMENT)
        if electrical_window:
            committed_return = electrical_return_evidence(db, record.contract, record.service)

    for item in sources:
        source = RecoverySource.model_validate(item)
        if source.run_id != run_id or not in_scope(db, FARM_ID, source.asset_id):
            raise RecoveryConflict("Recovery source run or asset is outside this farm context.")
        if source.measurement == SENSOR_MEASUREMENT and not sensor_input(db, clock, source):
            raise RecoveryConflict("Sensor source must match its original independent check.")
        insert_immutable(db, "recovery_sources", "run_id", run_id, source)
    linked = False
    for item in observations:
        sample = RecoveryObservation.model_validate(item)
        source = source_by_id(db, run_id, sample.source_id)
        if (sample.run_id != run_id or source is None or sample.farm_time > clock.farm_time
                or not in_scope(db, FARM_ID, sample.asset_id)):
            raise RecoveryConflict("Observation source, scope or timestamp is outside committed recovery inputs.")
        electrical_component = source.kind == "component_test" and (
            electrical_window or source.calibration in REPAIR_CALIBRATIONS.values()
        )
        if electrical_component or is_return_observation_id(sample.id):
            if committed_return is None or sample != committed_return[0]:
                raise RecoveryConflict("Electrical component evidence must match the committed repair reading.")
        if source.measurement == SENSOR_MEASUREMENT and not sensor_input(db, clock, source, sample, record):
            raise RecoveryConflict("Sensor evidence must match the original job and committed readings for its channel and minute.")
        if record and record.contract.draft.measurement == SENSOR_MEASUREMENT and source not in record.contract.sources:
            raise RecoveryConflict("The observation source is outside the sensor contract.")
        created = insert_immutable(db, "recovery_samples", "run_id", run_id, sample, source_id=source.id)
        if contract_id is not None and source.kind == "component_test":
            linked = linked or (created and source.id in record.contract.draft.component_source_ids)
        elif contract_id is not None:
            inserted = db.execute("INSERT OR IGNORE INTO recovery_post_samples VALUES (?, ?, ?)",
                                  (contract_id, run_id, sample.id)).rowcount
            linked = linked or bool(inserted)
    for item in checks:
        check = RecoveryCheck.model_validate(item)
        if (check.run_id != run_id or check.farm_time > clock.farm_time
                or not in_scope(db, FARM_ID, check.asset_id)):
            raise RecoveryConflict("Component check scope or timestamp is outside committed recovery inputs.")
        if electrical_window and (committed_return is None or check != committed_return[1]):
            raise RecoveryConflict("Electrical component checks must match the committed repair reading.")
        if record.contract.draft.measurement == SENSOR_MEASUREMENT:
            raise RecoveryConflict("Code checks the exact sensor return and independent follow-up observations.")
        inserted = insert_immutable(db, "recovery_checks", "contract_id", contract_id, check)
        linked = linked or inserted
    if contract_id is not None and linked:
        if rejected_minute:
            # The simulator supplies only this new minute, after applying the frozen
            # gate. A rejected sample cannot change prior eligibility or supply a check.
            for rejection in rejected_minute:
                db.execute("UPDATE recovery_windows SET post_evidence = json_insert(post_evidence, '$[#]', json(?)) "
                           "WHERE contract_id = ?", (rejection.model_dump_json(), contract_id))
            recovery_event(db, clock, case, contract_id, "case.verification_evidence")
        else:
            evaluate(db, clock, case, record, expires=clock.farm_time > record.expires_at, evidence_changed=True)
