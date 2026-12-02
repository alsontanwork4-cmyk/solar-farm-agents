"""Explicit deterministic browser data. No jobs or model responses are created here."""

from contextlib import asynccontextmanager
from datetime import datetime, timedelta

import httpx
from anyio import fail_after, sleep, to_thread

from tests.test_case_queue import QUEUE
from tests.test_recovery_numerics import samples
from tests.test_recovery_workflow import prepare, receipt
from tests.test_replay import SCENARIO, SNAPSHOT


def with_recovery_evidence(app, wall, *, scenario_end=False):
    original = app.router.lifespan_context

    @asynccontextmanager
    async def lifespan(instance):
        async with original(instance), httpx.AsyncClient(
            transport=httpx.ASGITransport(app), base_url="http://fixture",
        ) as client:
            response = await client.get(SNAPSHOT)
            ready = response.json()["replay"]
            start = await client.post(f"{SCENARIO}/start", json={"run_id": ready["run_id"], "version": ready["version"]})
            start.raise_for_status()

            async def tick(target):
                wall.seconds = target - ready["tick"]
                with fail_after(10):
                    while True:
                        current = (await client.get(SNAPSHOT)).json()["replay"]
                        if current["tick"] == target:
                            return datetime.fromisoformat(current["farm_time"])
                        await sleep(.03)

            now = await tick(545)
            case, = (await client.get(QUEUE)).json()["cases"]
            recovery = app.state.recovery
            if scenario_end:
                now = await tick(3430)
            registered, post = await to_thread.run_sync(prepare, recovery, case, now)
            contract = registered.contract
            returned = receipt(now)
            await tick(3433 if scenario_end else 548)
            await to_thread.run_sync(recovery.record_return, case["run_id"], contract.id, returned)
            if scenario_end:
                await tick(4320)
                yield
                return
            await tick(570)
            observations = samples(post, [.96] * 16, returned.returned_to_service_at + timedelta(minutes=5))
            observations = (observations[0].model_copy(update={"clipped": True}), *observations[1:])
            await to_thread.run_sync(lambda: recovery.ingest(case["run_id"], observations=observations, contract_id=contract.id))
            await to_thread.run_sync(recovery.register, case["run_id"], case["id"], contract.draft.model_copy(update={
                "supersedes_id": contract.id, "required_checks": ("electrical",),
            }))
            yield

    app.router.lifespan_context = lifespan
