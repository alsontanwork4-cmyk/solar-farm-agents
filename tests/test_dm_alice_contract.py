"""The external Helio chat contract: persona alice's DM threads answer on the platform's read tools.

The Helio Command Centre frontend uses only these calls:
  POST /api/conversations/dm-alice-<agent_id>/messages?demo_persona_id=alice
  GET  /api/conversations/dm-alice-<agent_id>/messages?message_ids=<id>&demo_persona_id=alice  (poll until turn.reply)
Farm Manager (Helio's chat agent) is the thread that must work; the other two are pinned with it.
"""

import json
from time import monotonic, sleep

import httpx
import pytest
from fastapi.testclient import TestClient

from backend.api import create_app
from backend.vsf.config import AGENT_ROLES
from backend.vsf.runtime import VsfService
from backend.vsf.tools import PLATFORM_ROLE_TOOLS, READ_TOOLS, WRITE_TOOLS
from tests.model_proxy_fakes import scope_proxy
from tests.test_operations import answer

THREADS = {
    "dm-alice-farm_manager": "farm_manager",
    "dm-alice-platform_engineer": "platform_engineer",
    "dm-alice-field_ops_manager": "field_ops_manager",
}
ACCEPTED_FIELDS = {"client_message_id", "message_id", "task_id", "recipient_id", "context_epoch"}
TURN_FIELDS = {"accepted", "request", "task", "reply", "runtime_observed", "consultations",
               "unresolved_correction", "source_dependent", "revision"}
MESSAGE_FIELDS = {"id", "actor_id", "actor_kind", "text", "audience", "farm_time", "wall_time"}


@pytest.fixture
def platform_app(tmp_path, monkeypatch, vsf_backend):
    """The app as deployed for Helio: platform credentials set, the event-driven role runtimes idle."""
    scope_proxy(monkeypatch)
    monkeypatch.setenv("SOLAR_VSF_URL", vsf_backend.url)
    monkeypatch.setenv("SOLAR_VSF_CREDENTIALS_FILE", str(vsf_backend.credentials_file))

    async def idle(_self):
        return None
    monkeypatch.setattr(VsfService, "run", idle)
    requests = []

    async def model(request):
        body = json.loads(request.content)
        requests.append(body)
        return answer(len(requests), "Scripted reply for Helio.")

    return create_app(tmp_path / "farm.sqlite3", operations_transport=httpx.MockTransport(model)), requests


@pytest.mark.parametrize("thread", list(THREADS))
def test_helio_dm_threads_answer_on_platform_read_tools(platform_app, thread):
    app, requests = platform_app
    role = THREADS[thread]
    url = f"/api/conversations/{thread}/messages"
    persona = {"demo_persona_id": "alice"}
    with TestClient(app) as client:
        epoch = client.get("/api/bootstrap", params=persona).json()["context_epoch"]
        posted = client.post(url, params=persona, json={
            "client_message_id": f"helio-{role}", "context_epoch": epoch, "text": "How is the plant today?",
        })
        assert posted.status_code == 202, posted.text
        accepted = posted.json()
        assert ACCEPTED_FIELDS <= set(accepted)
        assert (accepted["client_message_id"], accepted["recipient_id"], accepted["context_epoch"]) == (
            f"helio-{role}", role, epoch)

        deadline = monotonic() + 10
        while True:
            polled = client.get(url, params={**persona, "message_ids": accepted["message_id"]})
            assert polled.status_code == 200, polled.text
            page = polled.json()
            turn, = page["turns"]
            # Helio stops polling once the reply appears; the task settles to done right after.
            if (turn["reply"] and turn["task"]["state"] == "done") or monotonic() > deadline:
                break
            sleep(0.05)

    assert {"context_epoch", "turns", "next_before_message_id"} <= set(page)
    assert TURN_FIELDS <= set(turn)
    assert turn["accepted"] == accepted
    assert MESSAGE_FIELDS <= set(turn["request"])
    assert (turn["request"]["id"], turn["request"]["actor_id"]) == (accepted["message_id"], "alice")
    assert turn["task"]["state"] == "done", turn["task"]
    reply = turn["reply"]
    assert reply is not None and MESSAGE_FIELDS <= set(reply)
    assert (reply["actor_id"], reply["actor_kind"], reply["text"]) == (role, "agent", "Scripted reply for Helio.")
    assert reply["audience"] == turn["request"]["audience"] == "alice"

    advertised = {tool["name"] for tool in requests[0]["tools"]}
    assert PLATFORM_ROLE_TOOLS[AGENT_ROLES[role]] & READ_TOOLS <= advertised
    assert advertised & WRITE_TOOLS == set()
