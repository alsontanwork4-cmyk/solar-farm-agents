from datetime import UTC, datetime, timedelta

import pytest

from fastapi.testclient import TestClient

from backend.api import create_app
from backend.recovery_contracts import RecoveryServiceReceipt
from tests.test_case_queue import QUEUE, replay_to
from tests.test_platform_diagnosis import FIXTURE
from tests.test_recovery_numerics import ASSET, draft, samples, source
from tests.test_replay import WallClock


def prepare(recovery, case, now, *, poa_reference_id="independent-poa", history_from=None, **updates):
    run_id = case["run_id"]
    asset = updates.get("asset_id", ASSET)
    measurement = updates.get("measurement", "ac_pi")
    history, faulted, post = (
        source(id, kind, asset=asset, measurement=measurement).model_copy(
            update={"run_id": run_id, "poa_reference_id": poa_reference_id},
        )
        for id, kind in (("history", "healthy_history"), ("faulted", "faulted_baseline"), ("post", "follow_up"))
    )
    performance = measurement in ("ac_pi", "dc_pi")
    baseline_end = now - timedelta(minutes=4)
    baseline_start = baseline_end - timedelta(minutes=9)
    readings = samples(faulted, [.70] * 10, baseline_start) if performance else ()
    reference = history_from(history) if history_from else samples(history, [.96] * 12, now - timedelta(hours=2))
    recovery.ingest(run_id, sources=(history, faulted, post), observations=(*reference, *readings))
    proposal = draft(
        reference_from=reference[0].farm_time, reference_until=reference[-1].farm_time,
        baseline_from=baseline_start, baseline_until=baseline_end,
        baseline_source_ids=["faulted"] if performance else [], **updates,
    )
    return recovery.register(run_id, case["id"], proposal), post


def receipt(now, asset=ASSET, id="fixture-service"):
    return RecoveryServiceReceipt(
        id=id, asset_id=asset, attended_at=now + timedelta(minutes=1),
        work_completed_at=now + timedelta(minutes=2), returned_to_service_at=now + timedelta(minutes=3),
    )


def test_committed_window_queues_one_interpretation_and_preserves_old_verdict(tmp_path):
    wall = WallClock()
    db_path = tmp_path / "farm.sqlite3"
    app = create_app(db_path, monotonic=wall, replay_fixture=FIXTURE, platform_enabled=False)
    with TestClient(app) as client:
        now = datetime.fromisoformat(replay_to(client, wall, 525)["farm_time"])
        case, = client.get(QUEUE).json()["cases"]
        run_id = case["run_id"]
        recovery = app.state.recovery
        registered, post = prepare(recovery, case, now)
        contract = registered.contract
        path = f"{QUEUE}/{case['id']}"
        assert client.get(path).json()["recovery"][0]["state"] == "registered"
        returned = receipt(now)
        replay_to(client, wall, 528)
        recovery.record_return(run_id, contract.id, returned)
        assert client.get(path).json()["stage"] == "awaiting_verification"
        replay_to(client, wall, 548)
        observations = samples(post, [.96] * 15, returned.returned_to_service_at + timedelta(minutes=5))
        recovery.ingest(run_id, observations=observations, contract_id=contract.id)
        recovery.ingest(run_id, observations=observations, contract_id=contract.id)
        detail = client.get(path).json()
        original, = detail["recovery"]
        assert original["verdict"]["window"]["status"] == "recovered"
        assert original["service"]["attended_at"] < original["service"]["work_completed_at"]
        assert original["service"]["work_completed_at"] < original["service"]["returned_to_service_at"]
        assert original["service"]["returned_to_service_at"] < original["verdict"]["verified_at"]
        interpretation, = [t for t in detail["tasks"] if t["kind"] == "recovery_interpretation"]
        decision, = [t for t in detail["tasks"] if t["kind"] == "decision"]
        assert interpretation["state"] == "ready"
        assert decision["state"] == "waiting"
        assert decision["dependency_ids"] == [interpretation["id"]]

        revised = recovery.register(run_id, case["id"], contract.draft.model_copy(update={
            "expected_effect": "Require a follow-up electrical check.",
            "supersedes_id": contract.id, "required_checks": ("electrical",),
        }))
        assert revised.contract.version == 2 and revised.verdict is None
        old, new = client.get(path).json()["recovery"]
        assert old == original
        assert new["contract"]["id"] != contract.id

    from tests.test_events import replay, serve

    restarted = create_app(db_path, monotonic=wall, platform_enabled=False)
    with serve(restarted) as port:
        readiness, = [event for event in replay(port) if event["kind"] == "case.verification_window_ready"]
        assert readiness["payload"]["recovery_verdict_id"] == original["verdict"]["id"]


@pytest.mark.parametrize("mode", [
    "valid", "partial", "component_unsupported", "component_out_of_range", "component_wrong_type",
    "component_valid", "component_conflict", "component_failed", "component_late_adverse",
    "held", "invalid", "cancelled", "budget",
])
def test_platform_interpretation_and_manager_dependency(tmp_path, monkeypatch, mode):
    import asyncio
    import json
    from threading import Event
    from time import monotonic, sleep

    import httpx

    from backend.case_contracts import CaseEvidence
    from backend.case_store import record_candidate
    from backend.detector import Candidate
    from backend.platform_config import PlatformLimits
    from backend.recovery_contracts import RecoveryCheck, RecoveryComponentProtocol, SupportedManagerDecision
    from tests.test_platform_diagnosis import answer_response, assessment, result_from, scope_proxy, settled, tool_response

    scope_proxy(monkeypatch)
    requests = []
    interpretation_started = Event()

    async def proxy(request):
        body = json.loads(request.content)
        requests.append(body)
        if "Interpret this committed case checkpoint." in json.dumps(body["input"]):
            first_content = body["input"][0]["content"]
            text = first_content if isinstance(first_content, str) else first_content[0]["text"]
            checkpoint = json.loads(text.split("\n", 1)[1])
            result = checkpoint["verification"]
            assert not body.get("tools")
            if mode == "cancelled":
                interpretation_started.set()
                await asyncio.sleep(5)
            return answer_response(len(requests), {
                "contract_id": result["contract_id"], "verdict_id": result["verdict_id"],
                "calculation_id": result["calculation"]["id"], "finding": result["allowed_finding"],
                "evidence_ids": [result["verdict_id"]] if mode != "invalid" else ["unknown-evidence"],
                "next_test": next(iter(result["allowed_next_tests"]), None),
            })
        if len(requests) == 1:
            return tool_response(1, "check_data_quality")
        return answer_response(2, assessment(result_from(body)["evidence_id"]))

    wall = WallClock()
    app = create_app(
        tmp_path / "farm.sqlite3", monotonic=wall, replay_fixture=FIXTURE,
        platform_transport=httpx.MockTransport(proxy),
        platform_limits=PlatformLimits(case_turns=2) if mode == "budget" else None,
    )
    with TestClient(app) as client:
        replay_to(client, wall, 514)
        case, = client.get(QUEUE).json()["cases"]
        settled(client, case["id"])
        now = datetime.fromisoformat(replay_to(client, wall, 545)["farm_time"])
        recovery = app.state.recovery
        if mode == "held":
            def apply_existing_hold(db, clock):
                item = CaseEvidence(rule="loss", tick=clock.tick, farm_time=clock.farm_time,
                                    asset_id=ASSET, quality="incomplete", summary="Fixture coverage hold.")
                record_candidate(db, clock, Candidate(ASSET, "equipment", [item]), clock.farm_time, datetime.now(UTC))
            recovery.replay.case_transaction(apply_existing_hold)
        component_check = mode == "partial" or mode.startswith("component_")
        asset = f"{ASSET}-M01" if mode == "partial" else ASSET
        config = {"asset_id": asset, "measurement": "dc_pi", "required_checks": ["string-current"]} if component_check else {}
        if component_check:
            check_source = source(
                "clamp", "component_test", asset=asset, measurement="dc_pi",
                component_protocol=RecoveryComponentProtocol(check="string-current", unit="A", lower=4, upper=6),
            ).model_copy(update={"run_id": case["run_id"]})
            recovery.ingest(case["run_id"], sources=(check_source,))
            config["component_source_ids"] = [check_source.id]
        prereg, post = prepare(recovery, case, now, **config)
        contract = prereg.contract
        if mode == "valid":
            assert recovery.authorize_restoration(case["run_id"], contract.id, asset) == contract
        returned = receipt(now, asset=asset)
        replay_to(client, wall, 548)
        recovery.record_return(case["run_id"], contract.id, returned)
        replay_to(client, wall, 568)
        def current_receipt(label, time, measured, claimed="pass", *, feed=None):
            feed = check_source if feed is None else feed
            check = RecoveryCheck(
                id=f"current-{label}", check="string-current", run_id=case["run_id"], asset_id=asset,
                farm_time=time, outcome=claimed, evidence_id=f"test-current-{label}",
            )
            item, = samples(feed, [measured / 100], time)
            return check, item.model_copy(update={"id": check.evidence_id})

        start = returned.returned_to_service_at + timedelta(minutes=5)
        observed = samples(post, [.96] * 15, start)
        checks = ()
        if component_check:
            first, sample = current_receipt(
                "first", start, 8 if mode == "component_out_of_range" else 5,
                feed=post if mode == "component_wrong_type" else None,
            )
            checks = (first,)
            if mode != "component_unsupported":
                observed += (sample,)
            if mode in ("component_conflict", "component_failed"):
                adverse, sample = current_receipt(
                    "second", start + timedelta(minutes=1), 8,
                    "pass" if mode == "component_conflict" else "fail",
                )
                checks += (adverse,)
                observed += (sample,)
        recovery.ingest(case["run_id"], contract_id=contract.id, observations=observed, checks=checks)
        path = f"{QUEUE}/{case['id']}"
        if mode in ("component_unsupported", "component_wrong_type"):
            pending, = client.get(path).json()["recovery"]
            assert pending["state"] == "waiting" and pending["verdict"] is None
            return
        if mode == "cancelled":
            assert interpretation_started.wait(5)
            stopped = client.post(f"{path}/diagnostic/stop", json={
                "run_id": case["run_id"], "task_id": f"{contract.id}:recovery_interpretation",
            })
            assert stopped.status_code == 200
        end = monotonic() + 8
        while monotonic() < end:
            detail = client.get(path).json()
            parent, = [t for t in detail["tasks"] if t["kind"] == "recovery_interpretation"]
            if parent["state"] in ("done", "blocked", "cancelled"):
                break
            sleep(.025)
        successor, = [t for t in detail["tasks"] if t["dependency_ids"] == [parent["id"]]]
        result, = detail["recovery"]
        window = result["verdict"]["window"]
        adverse_result = mode in ("component_out_of_range", "component_conflict", "component_failed")
        assert window["status"] == ("not_recovered" if adverse_result else "recovered")
        if adverse_result:
            binding = "test-current-first" if mode == "component_out_of_range" else "test-current-second"
            assert any(check["outcome"] == "fail" and check["evidence_id"] == binding for check in window["checks"])
            if mode != "component_failed":
                assert any("measured fail" in note and "reported pass" in note for note in window["limitations"])
        failure = {"invalid": "invalid_output", "cancelled": "stopped", "budget": "case_limit"}.get(mode)
        if failure:
            assert parent["state"] == ("cancelled" if mode == "cancelled" else "blocked"), parent["last_outcome"]
            assert parent["last_outcome"]["code"] == failure
            assert detail["stage"] == "awaiting_verification" and successor["state"] == "blocked"
            assert result["interpretation"] is None
            assert len(requests) == {"invalid": 4, "cancelled": 3, "budget": 2}[mode]
            if mode == "invalid":
                assert "unknown-evidence" in parent["runtime_observed"]["partial_output"]
        else:
            assert parent["state"] == "done", parent["last_outcome"]
            assert detail["stage"] == "decision_ready" and successor["state"] == "ready"
            assert result["interpretation"]["contract_id"] == result["contract"]["id"]
            assert result["interpretation"]["verdict_id"] == result["verdict"]["id"]
            assert len(requests) == 3
            assert requests[-1]["reasoning"]["effort"] == "high" and requests[-1]["service_tier"] == "fast"
        decision = SupportedManagerDecision(
            recipient="farm_manager", action="resolve", case_id=case["id"], run_id=case["run_id"],
            contract_id=contract.id, verdict_id=result["verdict"]["id"], interpretation_task_id=parent["id"],
            evidence_ids=(result["verdict"]["id"],), rationale="The registered affected inverter recovered.",
        )
        gate = recovery.closure_gate(decision)
        assert gate.allowed == (mode in ("valid", "component_valid", "component_late_adverse"))
        if mode == "component_late_adverse":
            clock_now = datetime.fromisoformat(replay_to(client, wall, 569)["farm_time"])
            adverse, observed = current_receipt("late", clock_now, 8)
            recovery.ingest(case["run_id"], contract_id=contract.id, observations=(observed,), checks=(adverse,))
            recovery.ingest(case["run_id"], contract_id=contract.id, observations=(observed,), checks=(adverse,))
            assert not recovery.closure_gate(decision).allowed
            assert client.get(path).json()["recovery"][0]["verdict"] == result["verdict"]
        if mode == "partial":
            assert any("part of the affected case" in reason for reason in gate.reasons)
        if mode == "held":
            assert any("active closure hold" in reason for reason in gate.reasons)
        if mode == "valid":
            denied = recovery.closure_gate(decision.model_copy(update={"evidence_ids": ("unknown",)}))
            assert not denied.allowed
            clock_now = datetime.fromisoformat(replay_to(client, wall, 569)["farm_time"])
            sample, = samples(post, [.96], clock_now)
            contradiction = sample.model_copy(update={"id": "late-contradiction", "quality": "contradictory"})
            recovery.ingest(case["run_id"], contract_id=contract.id, observations=(contradiction,))
            assert not recovery.closure_gate(decision).allowed
            assert client.get(path).json()["recovery"][0]["verdict"] == result["verdict"]
        assert client.get(path).json()["stage"] == detail["stage"]


def test_platform_mcp_registers_from_committed_sources(tmp_path, monkeypatch):
    import asyncio
    import json

    import httpx

    from backend.recovery_contracts import RecoveryCriteria
    from tests.test_platform_diagnosis import answer_response, assessment, result_from, scope_proxy, settled, tool_response
    from tests.test_replay import clock, command

    scope_proxy(monkeypatch)
    requests = []

    async def proxy(request):
        body = json.loads(request.content)
        requests.append(body)
        number = len(requests)
        if number == 1:
            assert "get_recovery_inputs" in {tool["name"] for tool in body["tools"]}
            return tool_response(number, "get_recovery_inputs")
        if number == 2:
            assert {source["id"] for source in result_from(body)["data"]["sources"]} == {"history", "faulted", "post"}
            await asyncio.to_thread(app.state.recovery.ingest, run_id, observations=samples(faulted, [.70] * 3, baseline_start))
            return tool_response(number, "register_recovery_contract", proposal.model_dump_json())
        if number == 3:
            data = result_from(body)["data"]
            assert data["pi_ref"] == pytest.approx(.96) and data["pi_before"] == pytest.approx(.70), data
            return tool_response(number, "check_data_quality")
        return answer_response(number, assessment(result_from(body)["evidence_id"]))

    wall = WallClock()
    app = create_app(tmp_path / "farm.sqlite3", monotonic=wall, replay_fixture=FIXTURE,
                     platform_transport=httpx.MockTransport(proxy),
                     recovery_criteria=RecoveryCriteria(version="fixture-initial-three-minutes", pre_samples=3))
    with TestClient(app) as client:
        start = command(client, "start", clock(client)).json()
        now = datetime.fromisoformat(start["farm_time"])
        run_id = start["run_id"]
        history, faulted, post = (
            source(id, kind).model_copy(update={"run_id": run_id})
            for id, kind in (("history", "healthy_history"), ("faulted", "faulted_baseline"), ("post", "follow_up"))
        )
        baseline_start = now + timedelta(minutes=2)
        proposal = draft(reference_from=now - timedelta(days=1), reference_until=now - timedelta(hours=1),
                         baseline_from=baseline_start, baseline_until=baseline_start + timedelta(minutes=2))
        app.state.recovery.ingest(run_id, sources=(history, faulted, post), observations=(
            *samples(history, [.96] * 12, now - timedelta(hours=2)),
        ))
        replay_to(client, wall, 514)
        case, = client.get(QUEUE).json()["cases"]
        detail = settled(client, case["id"])
        assert detail["stage"] == "decision_ready", detail["tasks"][0]["last_outcome"]
        assert [receipt["operation"] for receipt in detail["tasks"][0]["runtime_observed"]["tools"]] == [
            "get_recovery_inputs", "register_recovery_contract", "check_data_quality",
        ]
        registered, = detail["recovery"]
        assert registered["state"] == "registered"
        assert registered["contract"]["draft"]["asset_id"] == ASSET
        assert registered["contract"]["pi_ref"] == .96
        assert registered["contract"]["registered_by"] == "platform_engineer"
        assert registered["contract"]["registration_task_id"] == detail["tasks"][0]["id"]
        assert registered["verdict"] is None


def test_expiry_is_a_single_replayed_inconclusive_verdict(tmp_path):
    import httpx

    from backend.recovery_contracts import RecoveryCriteria
    from tests.test_events import replay, serve
    from tests.test_replay import clock, command

    wall = WallClock()
    app = create_app(
        tmp_path / "farm.sqlite3", monotonic=wall, replay_fixture=FIXTURE, platform_enabled=False,
        recovery_criteria=RecoveryCriteria(version="fixture-24-minutes-v1", expiry_minutes=24),
    )
    with serve(app) as port, httpx.Client(base_url=f"http://127.0.0.1:{port}") as client:
        now = datetime.fromisoformat(replay_to(client, wall, 545)["farm_time"])
        case, = client.get(QUEUE).json()["cases"]
        run_id = case["run_id"]
        recovery = app.state.recovery
        registered, post = prepare(recovery, case, now, required_checks=["string-current"])
        returned = receipt(now)
        replay_to(client, wall, 548)
        running = recovery.record_return(run_id, registered.contract.id, returned)
        assert running.expires_at == returned.returned_to_service_at + timedelta(minutes=24)
        current = replay_to(client, wall, 571)
        observations = samples(post, [.96] * 14, returned.returned_to_service_at + timedelta(minutes=5))
        recovery.ingest(run_id, contract_id=registered.contract.id, observations=observations)
        path = f"{QUEUE}/{case['id']}"
        pending, = client.get(path).json()["recovery"]
        assert pending["state"] == "waiting" and pending["verdict"] is None

        paused = command(client, "pause", current).json()
        wall.seconds += 180
        assert clock(client)["farm_time"] == paused["farm_time"]
        assert client.get(path).json()["recovery"][0]["verdict"] is None
        assert command(client, "resume", paused).status_code == 200
        replay_to(client, wall, 573)
        recovery.ingest(run_id, contract_id=registered.contract.id, observations=observations)
        final = client.get(path).json()
        expired, = final["recovery"]
        assert expired["state"] == "expired"
        assert expired["verdict"]["window"]["status"] == "inconclusive"
        assert datetime.fromisoformat(expired["verdict"]["verified_at"]) == running.expires_at
        assert any("Only 14 of 15" in reason for reason in expired["verdict"]["window"]["limitations"])
        assert any("Required checks missing" in reason for reason in expired["verdict"]["window"]["limitations"])
        assert [t["state"] for t in final["tasks"] if t["kind"] == "recovery_interpretation"] == ["ready"]

        events = replay(port, "bob")
        expiry, = [event for event in events if event["kind"] == "case.verification_window_expired"]
        assert expiry["payload"]["recovery_verdict_id"] == expired["verdict"]["id"]
        assert expiry["payload"]["recovery_contract_id"] == registered.contract.id
        assert not any(event["kind"] == "case.verification_window_expired"
                       for event in replay(port, "bob", last_id=expiry["id"]))
        assert command(client, "reset", clock(client)).status_code == 200
        assert client.get(path).status_code == 404
        assert not any(event["kind"].startswith("case.verification_") for event in replay(port, "bob"))


def observed_poa_window(client, run_id, feed, start, *, start_tick, count=15):
    weather_calculation = feed.measurement == "weather_consistency"
    response = client.get("/api/scenarios/healthy-day/history", params={
        "run_id": run_id, "asset_ids": ["WX-01", "FARM-01"] if weather_calculation else ["WX-01"],
        "from_tick": start_tick, "through_tick": start_tick + count - 1,
    })
    assert response.status_code == 200
    frames = response.json()["frames"]
    assert len(frames) == count
    recorded = []
    for item, frame in zip(samples(feed, [.96] * count, start), frames, strict=True):
        readings = {reading["channel"]: reading["value"] for reading in frame["observations"]}
        values = {"poa_wm2": readings["poa_east"]}
        if weather_calculation:
            # Each side has two installed 2,496 kW DC blocks. The detector's
            # proposed nameplate normalization uses a 0.91 AC factor.
            values.update(measured=readings["inverter_ac_total"],
                          expected=4992 * .91 * (readings["poa_east"] + readings["poa_west"]) / 1000)
        recorded.append(item.model_copy(update=values))
    return tuple(recorded)


@pytest.mark.parametrize(("proof", "equipment"), [
    ("missing", None), ("wrong_scope", None), ("unsupported", None), ("valid", None),
    ("off_grid", None), ("altered_poa", None), ("altered_power", None), ("altered_expectation", None),
    ("valid", "overlap_loss"), ("valid", "overlap_alarm"), ("valid", "late_overlap"),
    ("valid", "unrelated"), ("valid", "resolved"),
])
def test_weather_consistency_requires_committed_independent_proof(tmp_path, monkeypatch, proof, equipment):
    import json
    from time import monotonic, sleep

    import httpx

    from backend.case_contracts import CaseEvidence
    from backend.case_store import record_candidate
    from backend.detector import Candidate
    from backend.recovery_store import update_case
    from backend.recovery_contracts import RecoveryCheck, RecoveryCriteria, SupportedManagerDecision
    from backend.replay_fixture import CloudWindow, IrradianceReference, ReplayFixture
    from tests.test_platform_diagnosis import answer_response, assessment, result_from, scope_proxy, settled, tool_response

    scope_proxy(monkeypatch)
    requests = []

    async def proxy(request):
        body = json.loads(request.content)
        requests.append(body)
        number = len(requests)
        if "Interpret this committed case checkpoint." not in json.dumps(body["input"]):
            if any(item["type"] == "function_call_output" for item in body["input"] if "type" in item):
                return answer_response(number, assessment(result_from(body)["evidence_id"]))
            return tool_response(number, "check_data_quality")
        text = body["input"][0]["content"]
        result = json.loads(text.split("\n", 1)[1])["verification"]
        return answer_response(number, {
            "contract_id": result["contract_id"], "verdict_id": result["verdict_id"],
            "calculation_id": result["calculation"]["id"], "finding": result["allowed_finding"],
            "evidence_ids": [result["verdict_id"]],
            "next_test": next(iter(result["allowed_next_tests"]), None),
        })

    wall = WallClock()
    app = create_app(
        tmp_path / "farm.sqlite3", monotonic=wall, platform_transport=httpx.MockTransport(proxy),
        recovery_criteria=RecoveryCriteria(version="fixture-weather-24-minutes", expiry_minutes=24),
        replay_fixture=ReplayFixture(
            clouds=False, weather_gaps=(), cloud_windows=(CloudWindow(start_tick=520, end_tick=540, poa_fraction=.66),),
            poa_east=IrradianceReference(noise=0), poa_west=IrradianceReference(noise=0),
        ),
    )
    with TestClient(app) as client:
        current = replay_to(client, wall, 529)
        episode, = client.get(QUEUE).json()["weather_episodes"]
        response = client.post(f"{QUEUE}/weather/{episode['id']}/investigations", json={
            "run_id": current["run_id"], "version": current["version"], "command_id": "weather-recovery-control",
        })
        assert response.status_code == 202
        case = response.json()
        settled(client, case["id"])
        now = datetime.fromisoformat(replay_to(client, wall, 545)["farm_time"])
        recovery = app.state.recovery
        registered, post = prepare(
            recovery, case, now, asset_id=case["asset_id"], measurement="weather_consistency",
            poa_reference_id="alias-for-one-probe" if proof == "unsupported" else "poa_east",
            history_from=lambda history: observed_poa_window(
                client, case["run_id"], history, now - timedelta(minutes=35), start_tick=510, count=10,
            ),
        )
        run_id, contract = case["run_id"], registered.contract
        reading = recovery.begin_non_fault(run_id, contract.id)
        assert reading.service is None
        replay_to(client, wall, 561)
        def commit_equipment_case(db, clock):
            # An observed, separately scoped equipment record arriving from
            # an affected block. Timing and state vary across the controls.
            tick = 514 if equipment == "unrelated" else episode["onset_tick"]
            rule = "alarm" if equipment == "overlap_alarm" else "loss"
            signal = CaseEvidence(
                rule=rule, tick=tick, farm_time=clock.farm_time - timedelta(minutes=clock.tick - tick),
                asset_id=ASSET, quality="usable", summary="Deterministic localized equipment observation.",
            )
            equipment_case = record_candidate(
                db, clock, Candidate(ASSET, "equipment", [signal]), clock.farm_time, datetime.now(UTC),
            )
            if equipment == "resolved":
                update_case(db, equipment_case, "resolved", equipment_case.milestones)
            return equipment_case.id

        equipment_id = None
        if equipment and equipment != "late_overlap":
            equipment_id = recovery.replay.case_transaction(commit_equipment_case)

        observations = observed_poa_window(client, run_id, post, now, start_tick=545)
        evidence_id = observations[-1].id
        alterations = {
            "off_grid": ("farm_time", lambda item: item.farm_time + timedelta(seconds=30)),
            "altered_poa": ("poa_wm2", lambda item: 395.0),
            "altered_power": ("measured", lambda item: item.measured * 1.001),
            "altered_expectation": ("expected", lambda item: item.expected * 1.001),
        }
        if proof in alterations:
            field, alter = alterations[proof]
            observations = tuple(item.model_copy(update={field: alter(item)}) for item in observations[:-1]) + observations[-1:]
        if proof == "valid":
            first = observations[0]
            observations += (
                first.model_copy(update={"id": "repeat-first-minute"}),
                first.model_copy(update={"id": "altered-first-minute", "poa_wm2": first.poa_wm2 + 5}),
            )
        if proof == "missing":
            evidence_id = "never-committed"
        elif proof == "wrong_scope":
            evidence_id = "wrong-scope-observation"
            observations += (observations[-1].model_copy(update={"id": evidence_id, "asset_id": ASSET}),)
        checks = tuple(
            RecoveryCheck(id=f"weather-{name}", check=name, run_id=run_id, asset_id=case["asset_id"],
                          farm_time=now + timedelta(minutes=14), outcome="pass", evidence_id=evidence_id)
            for name in ("independent_reference", "fault_absence", "follow_up")
        )
        path = f"{QUEUE}/{case['id']}"
        recovery.ingest(run_id, contract_id=contract.id, observations=observations, checks=checks)
        recovery.ingest(run_id, contract_id=contract.id, observations=observations, checks=checks)
        if proof != "valid":
            waiting, = client.get(path).json()["recovery"]
            assert waiting["state"] == "waiting" and waiting["verdict"] is None
            if proof in alterations:
                qualified = [row for row in waiting["post_evidence"] if row["pi"] is not None]
                rejected = [row for row in waiting["post_evidence"] if row["reasons"]]
                assert [row["sample"]["id"] for row in qualified] == [evidence_id]
                reason = {
                    "off_grid": "no_committed_replay_minute",
                    "altered_poa": "replay_poa_value_mismatch",
                    "altered_power": "replay_production_value_mismatch",
                    "altered_expectation": "replay_production_value_mismatch",
                }[proof]
                assert len(rejected) == 14 and all(row["reasons"] == [reason] for row in rejected)
                # Additional receipts for the same real minute still count
                # as one observation.
                recovery.ingest(run_id, contract_id=contract.id, checks=tuple(
                    check.model_copy(update={"id": f"repeat-{check.id}"}) for check in checks
                ))
                replay_to(client, wall, 569)
                expired, = client.get(path).json()["recovery"]
                assert expired["state"] == "expired"
                window = expired["verdict"]["window"]
                assert window["status"] == "inconclusive" and window["calculation"]["n_eff_post"] == 1
                assert window["calculation"]["pi_after"] == pytest.approx(observations[-1].measured / observations[-1].expected)
                assert "follow_up" not in {item["check"] for item in window["checks"]}
            return
        committed, = client.get(path).json()["recovery"]
        assert committed["verdict"] is not None, [
            (row["sample"]["id"], row["reasons"]) for row in committed["post_evidence"] if row["reasons"]
        ]
        end = monotonic() + 8
        while monotonic() < end:
            detail = client.get(path).json()
            interpreted, = detail["recovery"]
            if interpreted["interpretation"]:
                break
            sleep(.025)
        blocked = equipment in ("overlap_loss", "overlap_alarm")
        expected_status = "inconclusive" if blocked else "consistent"
        assert interpreted["verdict"]["window"]["status"] == expected_status
        expected_finding = "insufficient_evidence" if blocked else "normalized_consistency"
        assert interpreted["interpretation"]["finding"] == expected_finding
        window = interpreted["verdict"]["window"]
        assert window["calculation"]["gain"] is None and window["calculation"]["n_eff_post"] == 15
        assert len(window["checks"]) == 3
        rejected = {row["sample"]["id"]: row["reasons"] for row in window["post_evidence"] if row["reasons"]}
        assert rejected == {
            "altered-first-minute": ["replay_poa_value_mismatch"],
            "repeat-first-minute": ["duplicate_observation_time"],
        }
        assert detail["milestones"]["returned_to_service_at"] is None
        verdict_id = interpreted["verdict"]["id"]
        decision = SupportedManagerDecision(
            recipient="farm_manager", action="resolve", case_id=case["id"], run_id=run_id,
            contract_id=contract.id, verdict_id=verdict_id, interpretation_task_id=f"{contract.id}:recovery_interpretation",
            evidence_ids=(verdict_id,), rationale="Trusted references, normalized observations and follow-up agree.",
        )
        assert recovery.closure_gate(decision).allowed == (not blocked)
        assert detail["stage"] == "decision_ready"
        if equipment == "late_overlap":
            equipment_id = recovery.replay.case_transaction(commit_equipment_case)
            assert not recovery.closure_gate(decision).allowed
            persisted, = client.get(f"{QUEUE}/{case['id']}").json()["recovery"]
            assert persisted["verdict"] == interpreted["verdict"]
        if equipment_id:
            equipment_detail = client.get(f"{QUEUE}/{equipment_id}").json()
            assert equipment_detail["category"] == "equipment"
            assert all(item["asset_id"] == ASSET for item in equipment_detail["evidence"])
            return

        def record_delayed_counterevidence(db, clock):
            evidence = CaseEvidence(
                rule="weather_residual", tick=episode["onset_tick"], farm_time=datetime.fromisoformat(episode["started_at"]),
                asset_id=case["asset_id"], quality="usable", summary="Localized output remained low after POA normalization.",
            )
            record_candidate(
                db, clock, Candidate(case["asset_id"], "weather", [evidence], weather_episode_id=episode["id"]),
                clock.farm_time, datetime.now(UTC),
            )
        recovery.replay.case_transaction(record_delayed_counterevidence)
        assert not recovery.closure_gate(decision).allowed


def test_recovery_baseline_and_revisions_belong_to_the_current_observed_episode(tmp_path):
    from backend.recovery_store import RecoveryConflict
    from backend.replay_fixture import InverterWindow, ReplayFixture

    wall = WallClock()
    fixture = ReplayFixture(clouds=False, weather_gaps=(), inverter_windows=tuple(
        InverterWindow(asset_id=ASSET, start_tick=start, end_tick=end, output_fraction=.65)
        for start, end in ((512, 528), (552, 576))
    ))
    app = create_app(tmp_path / "farm.sqlite3", monotonic=wall, replay_fixture=fixture, platform_enabled=False)
    with TestClient(app) as client:
        now = datetime.fromisoformat(replay_to(client, wall, 566)["farm_time"])
        current, prior = client.get(QUEUE).json()["cases"]
        assert prior["onset_tick"] == 512 and current["onset_tick"] == 552
        assert current["budget_id"] == prior["budget_id"]
        run_id = current["run_id"]
        prior_start = now - timedelta(minutes=52)
        current_start = now - timedelta(minutes=9)
        history, old, faulted, post = (
            source(id, kind).model_copy(update={"run_id": run_id})
            for id, kind in (("history", "healthy_history"), ("old", "faulted_baseline"),
                             ("faulted", "faulted_baseline"), ("post", "follow_up"))
        )
        recovery = app.state.recovery
        recovery.ingest(run_id, sources=(history, old, faulted, post), observations=(
            *samples(history, [.96] * 12, now - timedelta(hours=2)),
            *samples(old, [.45] * 10, prior_start),
            *samples(faulted, [.70] * 10, current_start),
        ))
        proposed = draft(reference_from=now - timedelta(days=1), reference_until=now - timedelta(hours=1),
                         baseline_from=prior_start, baseline_until=prior_start + timedelta(minutes=9),
                         baseline_source_ids=["old"])
        with pytest.raises(RecoveryConflict, match="episode onset"):
            recovery.register(run_id, current["id"], proposed)
        valid = proposed.model_copy(update={
            "baseline_from": current_start, "baseline_until": now, "baseline_source_ids": ("faulted",),
        })
        first = recovery.register(run_id, current["id"], valid).contract
        with pytest.raises(RecoveryConflict, match="episode onset"):
            recovery.register(run_id, current["id"], proposed.model_copy(update={"supersedes_id": first.id}))
        revised = recovery.register(run_id, current["id"], valid.model_copy(update={
            "supersedes_id": first.id, "expected_effect": "Restore the current episode's output.",
        })).contract
        returned = receipt(now)
        replay_to(client, wall, 569)
        recovery.record_return(run_id, revised.id, returned)
        replay_to(client, wall, 588)
        recovery.ingest(run_id, contract_id=revised.id, observations=samples(
            post, [.96] * 15, returned.returned_to_service_at + timedelta(minutes=5),
        ))
        old_version, active = client.get(f"{QUEUE}/{current['id']}").json()["recovery"]
        assert old_version["state"] == "superseded" and old_version["contract"]["id"] == first.id
        assert active["contract"]["pi_before"] == pytest.approx(.70)
        assert active["verdict"]["window"]["status"] == "recovered"


@pytest.mark.parametrize("proof", ["valid", "missing", "still_biased"])
def test_reference_consistency_rechecks_both_poa_channels_against_ghi(tmp_path, proof):
    from backend.recovery_contracts import RecoveryCheck, RecoveryCriteria
    from backend.replay_fixture import IrradianceReference, ReplayFixture, WeatherGap

    wall = WallClock()
    fixture = ReplayFixture(
        clouds=False,
        weather_gaps=tuple(WeatherGap(channel=channel, start_tick=512, end_tick=521, quality="missing")
                           for channel in ("poa_east", "poa_west")),
        poa_west=IrradianceReference(bias=.25 if proof == "still_biased" else 0, noise=0),
    )
    app = create_app(
        tmp_path / "farm.sqlite3", monotonic=wall, replay_fixture=fixture, platform_enabled=False,
        recovery_criteria=RecoveryCriteria(version="fixture-reference-30-minutes", expiry_minutes=30),
    )
    with TestClient(app) as client:
        now = datetime.fromisoformat(replay_to(client, wall, 533)["farm_time"])
        case, = [item for item in client.get(QUEUE).json()["cases"] if item["category"] == "reference"]
        recovery = app.state.recovery
        run_id = case["run_id"]
        registered, post = prepare(
            recovery, case, now, asset_id="WX-01", measurement="reference_consistency", poa_reference_id="poa_east",
        )
        returned = receipt(now, asset="WX-01")
        replay_to(client, wall, 536)
        recovery.record_return(run_id, registered.contract.id, returned)
        replay_to(client, wall, 555)
        observations = observed_poa_window(client, run_id, post, now + timedelta(minutes=8), start_tick=541)
        last = observations[-1]
        checks = tuple(RecoveryCheck(
            id=f"sensor-{name}", check=name, run_id=run_id, asset_id="WX-01", farm_time=last.farm_time,
            outcome="pass", evidence_id="uncommitted-sensor-proof" if proof == "missing" else last.id,
        ) for name in ("independent_reference", "data_quality"))
        recovery.ingest(run_id, contract_id=registered.contract.id, observations=observations, checks=checks)
        path = f"{QUEUE}/{case['id']}"
        after, = client.get(path).json()["recovery"]
        if proof == "valid":
            assert after["verdict"]["window"]["status"] == "consistent"
            assert after["verdict"]["window"]["calculation"]["gain"] is None
        else:
            assert after["state"] == "waiting"
            replay_to(client, wall, 566)
            expired, = client.get(path).json()["recovery"]
            assert expired["verdict"]["window"]["status"] == "inconclusive"
            assert "independent_reference" in " ".join(expired["verdict"]["window"]["limitations"])
