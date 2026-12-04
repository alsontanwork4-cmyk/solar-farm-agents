"""The platform's role tool contract, copied from agent-tools/roles.json at the pinned SHA (scripts/vsf-platform.json).

test_contract_pin checks this copy against the running platform; bump both together.
"""

from .config import Role

PLATFORM_ROLE_TOOLS: dict[Role, frozenset[str]] = {
    "pe": frozenset({
        "create_incident",
        "estimate_loss",
        "get_command",
        "get_device_realtime",
        "get_energy_report",
        "get_incident",
        "get_inverter_strings",
        "get_isolation",
        "get_optimizer_findings",
        "get_optimizers",
        "get_plant_status",
        "get_task",
        "get_vendor_ticket",
        "get_weather_forecast",
        "handoff",
        "list_alarms",
        "list_anomalies",
        "list_assets",
        "list_devices",
        "list_reports",
        "log_step",
        "propose_command",
        "query_history",
        "rank_optimizers",
        "rank_strings",
        "search_history",
        "update_incident",
    }),
    "ops": frozenset({
        "complete_module_replacement",
        "create_incident",
        "create_task",
        "create_vendor_ticket",
        "get_device_realtime",
        "get_incident",
        "get_isolation",
        "get_optimizer_findings",
        "get_optimizers",
        "get_plant_status",
        "get_task",
        "get_vendor_ticket",
        "get_weather_forecast",
        "handoff",
        "list_alarms",
        "list_anomalies",
        "list_assets",
        "list_devices",
        "list_reports",
        "log_step",
        "rank_optimizers",
        "request_isolation",
        "search_history",
        "update_incident",
    }),
    "mgr": frozenset({
        "create_incident",
        "decide_approval",
        "decide_isolation",
        "estimate_loss",
        "get_command",
        "get_device_realtime",
        "get_energy_report",
        "get_incident",
        "get_isolation",
        "get_optimizer_findings",
        "get_optimizers",
        "get_plant_status",
        "get_task",
        "get_vendor_ticket",
        "get_weather_forecast",
        "handoff",
        "list_alarms",
        "list_anomalies",
        "list_approvals",
        "list_assets",
        "list_reports",
        "log_step",
        "query_history",
        "rank_optimizers",
        "search_history",
        "submit_report",
        "update_incident",
    }),
}

# Manual §4: the tools that change platform state. Everything else a role holds is a read.
WRITE_TOOLS: frozenset[str] = frozenset({
    "create_incident", "update_incident", "log_step", "handoff", "create_task", "propose_command", "decide_approval",
    "create_vendor_ticket", "request_isolation", "decide_isolation", "complete_module_replacement", "submit_report",
})
READ_TOOLS: frozenset[str] = frozenset().union(*PLATFORM_ROLE_TOOLS.values()) - WRITE_TOOLS

# Tools this app serves itself next to the platform's (the platform owns search_history).
LOCAL_TOOLS: frozenset[str] = frozenset({"consult_peer", "query_supabase", "schedule_recheck"})

# The write tools whose schema accepts idempotency_key (README §3.4: the gateway fills it when absent).
IDEMPOTENT_TOOLS: frozenset[str] = WRITE_TOOLS - {"update_incident", "log_step", "decide_approval"}
