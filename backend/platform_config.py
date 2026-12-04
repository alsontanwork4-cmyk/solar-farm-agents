import json
from dataclasses import asdict, dataclass
from hashlib import sha256
from os import environ


@dataclass(frozen=True)
class PlatformLimits:
    # USD per million tokens, equivalently whole microdollars per token. These
    # are accounting ceilings for the proxy, whose invoice is unavailable.
    version: str = "platform-limits-v4"
    pricing_version: str = "cli-proxy-conservative-ceiling-v2"
    model: str = "gpt-6.2-sol"
    effort: str = "high"
    tier: str = "fast"
    input_usd_per_million: int = 15
    output_usd_per_million: int = 90
    # gpt-6.2-sol takes 922,000 input tokens of a 1,050,000 window, but bills input above
    # 272,000 tokens at twice the rate these ceilings assume. The window stops there, and the
    # input budget is that window less the reserves.
    input_target: int = 272_000
    context_window: int = 272_000
    response_reserve: int = 3_200
    safety_margin: int = 2_048
    root_turns: int = 12
    root_tools: int = 24
    case_starts: int = 12
    case_turns: int = 72
    case_tools: int = 180
    case_microusd: int = 5_000_000
    workspace_microusd: int = 25_000_000
    consecutive_failures: int = 2
    inactivity_seconds: float = 60
    request_seconds: float = 120
    root_seconds: float = 300

    def __post_init__(self):
        if not 0 < self.inactivity_seconds <= self.request_seconds <= 180 or not 0 < self.root_seconds <= 300:
            raise ValueError("Invalid Platform request or root deadline.")
        if min(self.input_usd_per_million, self.output_usd_per_million, self.response_reserve, self.safety_margin) <= 0:
            raise ValueError("Platform requires positive pricing and context reserves.")
        if min(self.root_turns, self.consecutive_failures, self.input_target, self.context_window) <= 0:
            raise ValueError("Platform requires positive model capacities and a failure threshold.")
        if min(self.root_tools, self.case_starts, self.case_turns, self.case_tools,
               self.case_microusd, self.workspace_microusd) < 0:
            raise ValueError("Platform allowances cannot be negative.")

    @property
    def input_budget(self) -> int:
        return min(self.input_target, self.context_window - self.response_reserve - self.safety_margin)

    @property
    def config_stamp(self) -> str:
        data = json.dumps(asdict(self), sort_keys=True).encode()
        return f"{self.version}:{sha256(data).hexdigest()[:12]}"

    @property
    def pricing_stamp(self) -> str:
        return f"{self.pricing_version}:{self.input_usd_per_million}:{self.output_usd_per_million}"

    @classmethod
    def configured(cls):
        # Set before the deployment starts. Both versions are copied onto receipts.
        options = {}
        for name in (
            "input_usd_per_million", "output_usd_per_million", "input_target", "context_window",
            "response_reserve", "safety_margin", "root_turns", "root_tools", "case_starts", "case_turns",
            "case_tools", "case_microusd", "workspace_microusd", "consecutive_failures",
        ):
            if value := environ.get(f"SOLAR_PLATFORM_{name.upper()}"):
                options[name] = int(value)
        for name in ("inactivity_seconds", "request_seconds", "root_seconds"):
            if value := environ.get(f"SOLAR_PLATFORM_{name.upper()}"):
                options[name] = float(value)
        for name in ("version", "pricing_version"):
            if value := environ.get(f"SOLAR_PLATFORM_{name.upper()}"):
                options[name] = value
        return cls(**options)


class DiagnosisHalt(Exception):
    def __init__(self, code, detail):
        super().__init__(detail)
        self.code = code
