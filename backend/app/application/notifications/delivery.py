from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from datetime import datetime
from typing import Protocol


@dataclass(frozen=True, slots=True)
class PushJob:
    id: str
    user_id: str
    dose_id: str
    subscription_id: str
    endpoint: str
    p256dh: str
    auth: str
    lease_token: str
    attempt_count: int
    expires_at: datetime


@dataclass(frozen=True, slots=True)
class PushResult:
    status: str
    error: str | None = None
    retry_after_seconds: int | None = None


class DeliveryQueue(Protocol):
    async def prepare(self, now: datetime) -> None: ...
    async def claim(self, now: datetime) -> PushJob | None: ...
    async def is_current(self, job: PushJob, now: datetime) -> bool: ...
    async def finish(self, job: PushJob, result: PushResult, now: datetime) -> bool: ...


async def deliver_notifications(
    queue: DeliveryQueue,
    send: Callable[[PushJob], Awaitable[PushResult]],
    clock: Callable[[], datetime],
    *,
    batch_size: int = 50,
    should_stop: Callable[[], bool] | None = None,
) -> int:
    await queue.prepare(clock())
    sent = 0
    for _ in range(batch_size):
        if should_stop and should_stop():
            break
        job = await queue.claim(clock())
        if job is None:
            break
        if not await queue.is_current(job, clock()):
            await queue.finish(job, PushResult("cancelled", "no_longer_due"), clock())
            continue
        result = await send(job)
        accepted = await queue.finish(job, result, clock())
        sent += int(accepted and result.status == "sent")
    return sent
