from typing import Literal

from pydantic import BaseModel

PortfolioKind = Literal["priority", "daily", "on_demand", "schedule"]


class PortfolioEvent(BaseModel):
    conversation_id: str
    run_id: str
    context_epoch: int
    record_id: str
    record_kind: PortfolioKind
    actor_id: str
