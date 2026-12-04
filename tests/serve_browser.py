"""The app as the Playwright browser tests run it: a temporary database, scripted model replies and local fakes.

SOLAR_E2E_VSF=1 runs it on the test's own pinned platform (tests/browser/server.ts passes SOLAR_VSF_*), so chat
reads the platform through each role's read-only tools. Without it the server has no platform: /api/vsf/status
reports "disabled" and chat answers from its local tools only. SOLAR_LIVE_OPERATIONS=1 sends chat to the real
local CLI Proxy instead of the scripted replies.
"""

import asyncio
import json
import os
from collections import defaultdict
from contextlib import ExitStack
from pathlib import Path
from tempfile import TemporaryDirectory

import uvicorn
import httpx

from backend.api import create_app
from tests.model_proxy_fakes import result_from, tool_response
from tests.test_operations import answer, decode_prompt
from tests.test_peer_consultation import PLANT_STATUS, consult, finding

MCP_SERVER_BROWSER_TOKEN = "warehouse-browser-fixture-token"
# A question that starts with "Hold " waits until the test releases it through /__test__/operations/release.
operations_holds: defaultdict[str, asyncio.Event] = defaultdict(asyncio.Event)


def has_output(body) -> bool:
    return any(item.get("type") == "function_call_output" for item in body["input"])


async def operations_proxy(request):
    """Scripted Responses API replies: read the plant from the platform when the role has that tool, then answer."""
    body = json.loads(request.content)
    tools = {tool.get("name") for tool in body["tools"]}
    if "Call get_selected_frames once." in body["instructions"]:
        output = next((item["output"] for item in body["input"] if item.get("type") == "function_call_output"), None)
        if output is None:
            return tool_response(1, "get_selected_frames")
        data = json.loads(output[0]["text"])["data"]
        assert len(output) == len(data["selection"]) + 1
        assert all(frame["type"] == "input_image" for frame in output[1:])
        ids = ", ".join(item["frame"]["id"] for item in data["selection"])
        return answer(2, f"A visible contrasting band appears in the snapshot ({ids}). Colorized IR has no numeric temperature.")
    if "Read-only specialist consultation." in body["instructions"]:
        if not has_output(body):
            return tool_response(2, "get_plant_status", PLANT_STATUS)
        return finding(3, result_from(body)["evidence_id"])
    if not has_output(body):
        question = decode_prompt(body)["Current attributed request and protected context"]["request"]["text"]
        if question.startswith("Hold "):
            await operations_holds[question].wait()
        if question.startswith("SOL-19 browser fixture:"):
            return consult(1)
        if question == "Find the earlier report text.":
            return tool_response(1, "search_chat_history", json.dumps({"query": "Prepare the plant report."}))
        if question == "An unrelated conversation.":
            return answer(2, "The unrelated conversation is visible.")
        if question == "Which tables are in the warehouse?":
            return tool_response(1, "warehouse__list_tables", "{}")
        if "get_plant_status" in tools:
            return tool_response(1, "get_plant_status", PLANT_STATUS)
        return answer(1, "No platform is connected, so I can only answer from this conversation.")
    result = result_from(body)
    data = result["data"]
    if data.get("provenance") == "external_mcp":
        return answer(2, f"{data['connector']} returned {json.dumps(data['content'])}.")
    if data.get("assignee_account"):
        return answer(4, "Manager recommends further comparison.")
    if "matches" in data:
        return answer(2, "Earlier report excerpt: " + data["matches"][0][-1]["text"])
    # A platform read: its envelope carries the platform's own data.
    return answer(2, f"{data['data']['plant_id']} is the selected plant. Evidence {result['evidence_id']}.")


def use_vsf_platform() -> None:
    """SOLAR_E2E_VSF=1: run the app on the test's platform (tests/browser/server.ts passes SOLAR_VSF_*).

    The event-driven role runtimes get no provider, so they stay idle and /api/vsf/status reports the model as
    missing; the platform's own events still flow. Chat still answers through the scripted replies.
    """
    if not (os.environ.get("SOLAR_VSF_URL") and os.environ.get("SOLAR_VSF_CREDENTIALS_FILE")):
        raise SystemExit("SOLAR_E2E_VSF=1 needs SOLAR_VSF_URL and SOLAR_VSF_CREDENTIALS_FILE from tests/browser/server.ts.")
    from backend.vsf import runtime

    def no_model(_limits):
        return None

    runtime.default_provider = no_model


def main() -> None:
    if os.environ.get("SOLAR_E2E_VSF") == "1":
        use_vsf_platform()
    else:
        # Without VSF mode the server has no platform, whatever the developer's shell says.
        os.environ.pop("SOLAR_VSF_CREDENTIALS_FILE", None)
    live_operations = os.environ.get("SOLAR_LIVE_OPERATIONS") == "1"
    if not live_operations:
        os.environ["OPENAI_API_KEY"] = "browser-test-proxy-key"
        os.environ["OPENAI_BASE_URL"] = "http://127.0.0.1:8317/v1"
    with TemporaryDirectory() as directory, ExitStack() as stack:
        app = create_app(
            Path(directory) / "farm.sqlite3",
            operations_transport=None if live_operations else httpx.MockTransport(operations_proxy),
        )
        if not live_operations:
            @app.post("/__test__/operations/release")
            async def release_operations(question: str):
                operations_holds[question].set()
                return {"released": True}

            app.router.routes.insert(0, app.router.routes.pop())

        # A local general MCP server for the remote MCP connector browser test, on a free port.
        from tests.remote_mcp_fixture import remote_app, warehouse_tools
        from tests.sse import serve

        mcp_port = stack.enter_context(serve(remote_app(warehouse_tools(), token=MCP_SERVER_BROWSER_TOKEN)))
        os.environ["SOLAR_REMOTE_MCP_LOOPBACK"] = "1"

        @app.get("/__test__/remote-mcp")
        def remote_mcp_endpoint():
            return {"endpoint": f"http://127.0.0.1:{mcp_port}/mcp"}

        app.router.routes.insert(0, app.router.routes.pop())

        # A local stand-in for Supabase's MCP and OAuth servers. Browser tests never reach supabase.com.
        from tests.supabase_fake import supabase_app

        supabase = {"first_token": "e2e-first", "refreshed_token": "e2e-refreshed", "tokens": {"e2e-refreshed"}}
        fake = stack.enter_context(serve(supabase_app(supabase)))
        os.environ["SOLAR_SUPABASE_MCP_URL"] = f"http://127.0.0.1:{fake}/mcp"
        os.environ["SOLAR_SUPABASE_API_URL"] = f"http://127.0.0.1:{fake}"
        uvicorn.run(app, host="127.0.0.1", port=int(os.environ.get("SOLAR_E2E_PORT", "5187")), log_level="warning",
                    timeout_graceful_shutdown=1)


if __name__ == "__main__":
    main()
