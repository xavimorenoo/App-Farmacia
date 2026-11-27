from dataclasses import dataclass
from datetime import datetime, timedelta

OVERDUE_WINDOW = timedelta(minutes=30)
DELIVERY_LEASE = timedelta(minutes=2)
MAX_ATTEMPTS = 5
LEGACY_DEVICE = "00000000-0000-0000-0000-000000000000"
GENERIC_TITLE = "App Medica"
GENERIC_BODY = "Tienes una toma pendiente. Abre App Medica para consultar tu pauta."


def is_due(scheduled_at: datetime, minutes_before: int, now: datetime) -> bool:
    return scheduled_at - timedelta(minutes=minutes_before) <= now < scheduled_at + OVERDUE_WINDOW


@dataclass(frozen=True, slots=True)
class LocalReceipt:
    user_id: str
    dose_id: str
    device_id: str
    claim_token: str
    lease_expires_at: datetime
    sent_at: datetime | None = None

    def blocks(self, now: datetime) -> bool:
        return self.sent_at is not None or self.lease_expires_at > now
