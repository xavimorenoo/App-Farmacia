from dataclasses import dataclass
from typing import Protocol


@dataclass(frozen=True)
class AttemptBudget:
    key: str
    bucket: int
    expires_at: int
    limit: int


class AuthThrottle(Protocol):
    async def allow(self, budgets: list[AttemptBudget]) -> bool: ...
