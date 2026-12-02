import json
import sqlite3
from datetime import UTC, datetime

from mcp.types import CallToolResult, TextContent, Tool, ToolAnnotations
from pydantic import Field, ValidationError

from .inspection_jobs_catalog import CATALOG, RESTORATION_UNITS
from .manager_contracts import ManagerRecord
from .manager_planning import PAGE_SIZE, SERVICE_QUOTES, catalog_page, estimate
from .manager_store import require_active
from .platform_config import DiagnosisHalt
from .replay import read_clock, site_for_replay
from .storage import connect

OPERATIONS = {
    "compare_action_options": "Read one frozen economic comparison with exact quotes and scopes, budget, and wait. "
    "Start with page=0 and use its estimate ID in your decision. Another page is useful only for a different inspection scope.",
    "get_inspection_catalog": "Find a specific inspection scope absent from the comparison page, with its quote and resources.",
}


class CatalogPage(ManagerRecord):
    page: int = Field(default=0, ge=0, le=200)


def tool_result(**payload):
    return CallToolResult(isError=payload["status"] != "ok", content=[
        TextContent(type="text", text=json.dumps(payload, ensure_ascii=False, separators=(",", ":"))),
    ])


class ManagerTools:
    operations = OPERATIONS

    def __init__(self, path, run, limits, policy, check_time):
        self.path = path
        self.run = run
        self.scope = run.scope
        self.limits = limits
        self.policy = policy
        self.check_time = check_time
        self.estimates = {}
        self.catalog_pages = set()
        self.decision_estimate = None

    def list(self):
        return [Tool(name=name, description=description, inputSchema=CatalogPage.model_json_schema(),
                     annotations=ToolAnnotations(readOnlyHint=True, openWorldHint=False))
                for name, description in self.operations.items()]

    def call(self, name, raw):
        if name not in self.operations:
            return tool_result(status="refused", code="out_of_scope", detail="The Manager has no grant for this operation.")
        try:
            args = CatalogPage.model_validate(raw)
            self.check_time()
            with connect(self.path) as db:
                db.execute("BEGIN")
                case = require_active(db, self.scope)
                clock = read_clock(db, site_for_replay(db))
                estimate_id = f"{self.scope.root_id}:estimate:{args.page}"
                delivered = self.decision_estimate or (estimate_id if estimate_id in self.estimates else None)
                if delivered:
                    return tool_result(status="refused", code="already_read",
                                       detail=f"Use frozen comparison {delivered} for this decision.")
                if name == "get_inspection_catalog":
                    if args.page in self.catalog_pages:
                        return tool_result(status="refused", code="already_read",
                                           detail=f"Catalog page {args.page} is already in this task's context.")
                    options, total, calendar = catalog_page(db, clock, case, args.page, self.run.repeat_assignment)
                    data = {
                        "page": args.page, "page_size": PAGE_SIZE, "target_option_count": total,
                        "targets": [item.model_dump(mode="json", exclude_none=True) for item in options],
                        "calendar": {key: item.model_dump(mode="json") for key, item in calendar.items()},
                        "inspection_types": {name: quote.target_unit for name, quote in CATALOG.items()},
                        "unavailable_service_types": {
                            action: {"target_kind": unit, "simulated_usd": cost, "farm_minutes": duration}
                            for action, (unit, duration, cost) in SERVICE_QUOTES.items()
                            if action not in RESTORATION_UNITS
                        },
                    }
                    self.catalog_pages.add(args.page)
                else:
                    result = estimate(self.path, db, clock, case, estimate_id, args.page, self.policy, self.limits,
                                      datetime.now(UTC), self.run.evidence_ids, self.run.repeat_assignment)
                    self.check_time()
                    self.estimates[estimate_id] = result
                    if any(option.kind == "close" or option.recovery_contract_id for option in result.options):
                        self.decision_estimate = estimate_id
                    data = result.model_dump(mode="json", exclude_none=True,
                                             exclude={"repeating_profile": True, "action_profiles": True, "action_inputs": True,
                                                      "modeled_rain": True, "forecast": {"rain"}, "assumptions": True})
                    data["model_basis"] = (
                        "Illustrative simulated shortfall, caps and costs on a repeating hourly export profile. "
                        "Conditions beyond published forecast validity are extrapolated."
                    )
                    if result.forecast:
                        data["forecast"]["rain_event_count"] = len(result.forecast.rain)
                    for item in data["options"]:
                        if not item["implemented"]:
                            item.pop("unavailable_reason", None)
                    # Keep only the option/projected decision values in the
                    # prompt. The complete frozen estimate is persisted.
                    missing = {name for option in result.comparison.options for name in option.missing_fields}
                    if missing:
                        data["comparison"]["missing_fields_across_incomplete_options"] = sorted(missing)
                    data["comparison"]["options"] = [
                        {
                            **{key: round(value, 3) if isinstance(value, float) else value
                               for key, value in option.items()
                               if key in ("id", "future_cost_usd", "net_usd", "recoverable_export_kwh", "break_even_hour")},
                            **({"net_range_usd": [round(bound, 3) for bound in option["net_range_usd"]]}
                               if "net_range_usd" in option else {}),
                            **({"incomplete": True} if option.get("missing_fields") else {}),
                        } for option in data["comparison"]["options"]
                    ]
            return tool_result(status="ok", data=data)
        except ValidationError:
            return tool_result(status="refused", code="invalid_arguments", detail="Use a bounded catalog page number.")
        except DiagnosisHalt as exc:
            return tool_result(status="refused", code=exc.code, detail=str(exc))
        except sqlite3.OperationalError as exc:
            if getattr(exc, "sqlite_errorcode", 0) & 0xff not in (sqlite3.SQLITE_BUSY, sqlite3.SQLITE_LOCKED):
                raise
            return tool_result(status="failed", code="transient_read", detail="The planning snapshot was temporarily busy.",
                               retryable=True)
