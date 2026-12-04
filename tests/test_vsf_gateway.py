"""The role gateway exposes exactly the platform's tools for a role, over that role's MCP endpoint."""

import asyncio
import json

import pytest

from backend.agent_definitions import definitions
from backend.agent_settings import LOCAL_TOOLS as CHAT_TOOLS
from backend.platform_config import PlatformLimits
from backend.vsf.client import VsfError
from backend.vsf.config import AGENT_ROLES, VsfSettings
from backend.vsf.gateway import VsfGateway, role_session
from backend.vsf.tools import LOCAL_TOOLS, PLATFORM_ROLE_TOOLS, READ_TOOLS, WRITE_TOOLS


class Halt(Exception):
    def __init__(self, code, detail):
        super().__init__(f"{code}: {detail}")
        self.code = code


class RecordingTrace:
    def __init__(self, limits=None):
        self.limits = limits or PlatformLimits()
        self.calls = []

    def check_time(self):
        pass

    def fail(self, code, detail):
        return Halt(code, detail)

    def record(self, name, arguments, result):
        self.calls.append((name, arguments, result))


def settings_for(vsf_backend):
    return VsfSettings.load({"SOLAR_VSF_URL": vsf_backend.url,
                             "SOLAR_VSF_CREDENTIALS_FILE": str(vsf_backend.credentials_file)})


def with_gateway(settings, role, mode, action, trace=None):
    async def run():
        async with VsfGateway(trace or RecordingTrace(), settings, role, mode=mode) as gateway:
            return await action(gateway)
    return asyncio.run(run())


def test_write_and_read_sets_partition_the_platform_tools():
    every = frozenset().union(*PLATFORM_ROLE_TOOLS.values())
    assert len(every) == 35 and len(WRITE_TOOLS) == 12 and len(READ_TOOLS) == 23
    assert READ_TOOLS == every - WRITE_TOOLS
    assert {role: len(tools) for role, tools in PLATFORM_ROLE_TOOLS.items()} == {"pe": 27, "ops": 24, "mgr": 27}


@pytest.mark.parametrize("role", ["pe", "ops", "mgr"])
def test_contract_pin(vsf_backend, role):
    async def names(gateway):
        return {tool.name for tool in await gateway.sdk_tools()}
    assert with_gateway(settings_for(vsf_backend), role, "case", names) == PLATFORM_ROLE_TOOLS[role]


@pytest.mark.parametrize("role", ["pe", "ops", "mgr"])
def test_chat_mode_exposes_no_write_tools(vsf_backend, role):
    async def names(gateway):
        return {tool.name for tool in await gateway.sdk_tools()}
    exposed = with_gateway(settings_for(vsf_backend), role, "chat", names)
    assert exposed & WRITE_TOOLS == set()
    assert exposed == PLATFORM_ROLE_TOOLS[role] & READ_TOOLS


def test_ops_token_cannot_open_mgr_endpoint(vsf_backend):
    async def open_wrong():
        async with role_session(settings_for(vsf_backend), "mgr", token_role="ops"):
            pass
    with pytest.raises(VsfError) as raised:
        asyncio.run(open_wrong())
    assert raised.value.status == 403


def test_ok_false_is_returned_not_raised(vsf_backend):
    trace = RecordingTrace()

    async def missing(gateway):
        return json.loads(await gateway.call("get_incident", {"incident_id": "INC-9999"}))
    result = with_gateway(settings_for(vsf_backend), "pe", "case", missing, trace)
    assert result["ok"] is False and result["error"]["code"] == "not_found"
    assert [name for name, _, _ in trace.calls] == ["get_incident"]


def test_chat_mode_refuses_a_write_call_without_forwarding(vsf_backend):
    trace = RecordingTrace()

    async def write(gateway):
        return json.loads(await gateway.call("log_step", {"incident_id": "INC-0001", "kind": "note", "text": "x"}))
    result = with_gateway(settings_for(vsf_backend), "pe", "chat", write, trace)
    assert result["ok"] is False and result["error"]["code"] == "not_allowed"


def test_tool_budget_and_repeats_stop_the_run(vsf_backend):
    async def spin(gateway):
        for _ in range(5):
            await gateway.call("get_incident", {"incident_id": "INC-9999"})
    with pytest.raises(Halt) as raised:
        with_gateway(settings_for(vsf_backend), "pe", "case", spin)
    assert raised.value.code == "repeat_limit"
    with pytest.raises(Halt) as raised:
        with_gateway(settings_for(vsf_backend), "pe", "case", spin, RecordingTrace(PlatformLimits(root_tools=1)))
    assert raised.value.code == "tool_limit"


def test_agent_json_tools_are_known():
    for agent_id, definition in definitions().items():
        role = AGENT_ROLES[agent_id]
        assert set(definition.tools) <= PLATFORM_ROLE_TOOLS[role] | LOCAL_TOOLS | set(CHAT_TOOLS), agent_id
        assert PLATFORM_ROLE_TOOLS[role] <= set(definition.tools), agent_id
        assert "vsf-platform" in definition.sources, agent_id
