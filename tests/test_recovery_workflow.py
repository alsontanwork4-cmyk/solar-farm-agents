from datetime import UTC, datetime, timedelta

import pytest

from fastapi.testclient import TestClient

from backend.api import create_app
from backend.recovery_contracts import RecoveryServiceReceipt
from tests.test_case_queue import QUEUE, replay_to
from tests.test_platform_diagnosis import FIXTURE
from tests.test_recovery_numerics import ASSET, draft, samples, source
from tests.test_replay import WallClock


def prepare(recovery, case, now, **updates):
    run_id = case["run_id"]
    asset = updates.get("asset_id", ASSET)
    measurement = updates.get("measurement", "ac_pi")
    history, faulted, post = (
        source(id, kind, asset=asset, measurement=measurement).model_copy(update={"run_id": run_id})
        for id, kind in (("history", "healthy_history"), ("faulted", "faulted_baseline"), ("post", "follow_up"))
    )
    recovery.ingest(run_id, sources=(history, faulted, post), observations=(
        *samples(history, [.96] * 12, now - timedelta(hours=2)),
        *samples(faulted, [.70] * 10, now - timedelta(minutes=9)),
    ))
    proposal = draft(
        reference_from=now - timedelta(days=1), reference_until=now - timedelta(hours=1),
        baseline_from=now - timedelta(minutes=9), baseline_until=now, **updates,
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


@pytest.mark.parametrize("mode", ["valid", "partial", "held", "invalid", "cancelled", "budget"])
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
    from backend.recovery_contracts import RecoveryCheck, SupportedManagerDecision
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
                "calculation_id": result["calculation"]["id"], "finding": "thresholds_met",
                "evidence_ids": [result["verdict_id"]] if mode != "invalid" else ["unknown-evidence"],
                "next_test": None,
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
        asset = f"{ASSET}-M01" if mode == "partial" else ASSET
        config = {"asset_id": asset, "measurement": "dc_pi", "required_checks": ["string-current"]} if mode == "partial" else {}
        prereg, post = prepare(recovery, case, now, **config)
        contract = prereg.contract
        if mode == "valid":
            assert recovery.authorize_restoration(case["run_id"], contract.id, asset) == contract
        returned = receipt(now, asset=asset)
        replay_to(client, wall, 548)
        recovery.record_return(case["run_id"], contract.id, returned)
        replay_to(client, wall, 568)
        checks = (RecoveryCheck(
            id="scoped-current", check="string-current", run_id=case["run_id"], asset_id=asset,
            farm_time=returned.returned_to_service_at + timedelta(minutes=5), outcome="pass",
            evidence_id="measured-current-at-mppt",
        ),) if mode == "partial" else ()
        recovery.ingest(case["run_id"], contract_id=contract.id, observations=samples(
            post, [.96] * 15, returned.returned_to_service_at + timedelta(minutes=5),
        ), checks=checks)
        path = f"{QUEUE}/{case['id']}"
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
        assert result["verdict"]["window"]["status"] == "recovered"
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
        assert gate.allowed == (mode == "valid")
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
    import json

    import httpx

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
            return tool_response(number, "register_recovery_contract", proposal.model_dump_json())
        if number == 3:
            assert result_from(body)["data"]["pi_ref"] == .96
            return tool_response(number, "check_data_quality")
        return answer_response(number, assessment(result_from(body)["evidence_id"]))

    wall = WallClock()
    app = create_app(tmp_path / "farm.sqlite3", monotonic=wall, replay_fixture=FIXTURE,
                     platform_transport=httpx.MockTransport(proxy))
    with TestClient(app) as client:
        start = command(client, "start", clock(client)).json()
        now = datetime.fromisoformat(start["farm_time"])
        run_id = start["run_id"]
        history, faulted, post = (
            source(id, kind).model_copy(update={"run_id": run_id})
            for id, kind in (("history", "healthy_history"), ("faulted", "faulted_baseline"), ("post", "follow_up"))
        )
        proposal = draft(reference_from=now - timedelta(days=1), reference_until=now - timedelta(hours=1),
                         baseline_from=now - timedelta(minutes=9), baseline_until=now)
        app.state.recovery.ingest(run_id, sources=(history, faulted, post), observations=(
            *samples(history, [.96] * 12, now - timedelta(hours=2)),
            *samples(faulted, [.70] * 10, now - timedelta(minutes=9)),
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


def test_weather_consistency_can_reach_closure_gate_without_service(tmp_path, monkeypatch):
    import json
    from time import monotonic, sleep

    import httpx

    from backend.case_contracts import CaseEvidence
    from backend.case_store import record_candidate
    from backend.detector import Candidate
    from backend.recovery_contracts import RecoveryCheck, SupportedManagerDecision
    from backend.replay_fixture import CloudWindow, ReplayFixture
    from tests.test_platform_diagnosis import answer_response, assessment, result_from, scope_proxy, settled, tool_response

    scope_proxy(monkeypatch)
    requests = []

    async def proxy(request):
        body = json.loads(request.content)
        requests.append(body)
        if len(requests) == 1:
            return tool_response(1, "check_data_quality")
        if len(requests) == 2:
            return answer_response(2, assessment(result_from(body)["evidence_id"]))
        text = body["input"][0]["content"]
        result = json.loads(text.split("\n", 1)[1])["verification"]
        assert result["status"] == "consistent"
        return answer_response(3, {
            "contract_id": result["contract_id"], "verdict_id": result["verdict_id"],
            "calculation_id": result["calculation"]["id"], "finding": "normalized_consistency",
            "evidence_ids": [result["verdict_id"]], "next_test": None,
        })

    wall = WallClock()
    app = create_app(
        tmp_path / "farm.sqlite3", monotonic=wall, platform_transport=httpx.MockTransport(proxy),
        replay_fixture=ReplayFixture(clouds=False, weather_gaps=(), cloud_windows=(
            CloudWindow(start_tick=520, end_tick=540, poa_fraction=.66),
        )),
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
        registered, post = prepare(recovery, case, now, asset_id=case["asset_id"], measurement="weather_consistency")
        run_id, contract = case["run_id"], registered.contract
        reading = recovery.begin_non_fault(run_id, contract.id)
        assert reading.service is None
        replay_to(client, wall, 561)
        recovery.ingest(
            run_id, contract_id=contract.id, observations=samples(post, [.96] * 15, now),
            checks=tuple(
                RecoveryCheck(id=f"weather-{name}", check=name, run_id=run_id, asset_id=case["asset_id"],
                              farm_time=now + timedelta(minutes=14), outcome="pass", evidence_id=f"observed-{name}")
                for name in ("independent_reference", "fault_absence", "follow_up")
            ),
        )
        end = monotonic() + 8
        while monotonic() < end:
            detail = client.get(f"{QUEUE}/{case['id']}").json()
            interpreted, = detail["recovery"]
            if interpreted["interpretation"]:
                break
            sleep(.025)
        assert interpreted["interpretation"]["finding"] == "normalized_consistency"
        assert interpreted["verdict"]["window"]["calculation"]["gain"] is None
        assert detail["milestones"]["returned_to_service_at"] is None
        verdict_id = interpreted["verdict"]["id"]
        decision = SupportedManagerDecision(
            recipient="farm_manager", action="resolve", case_id=case["id"], run_id=run_id,
            contract_id=contract.id, verdict_id=verdict_id, interpretation_task_id=f"{contract.id}:recovery_interpretation",
            evidence_ids=(verdict_id,), rationale="Trusted references, normalized observations and follow-up agree.",
        )
        assert recovery.closure_gate(decision).allowed
        assert detail["stage"] == "decision_ready"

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
