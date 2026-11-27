from sqlalchemy import and_, literal_column

from app.db.models import DoseRow, TreatmentRow
from app.domain.notifications.policy import OVERDUE_WINDOW


def due_conditions(now):
    return and_(
        DoseRow.status == "pending",
        DoseRow.notification_scheduled.is_(True),
        TreatmentRow.status == "active",
        TreatmentRow.reminder_enabled.is_(True),
        DoseRow.scheduled_at > now - OVERDUE_WINDOW,
        DoseRow.scheduled_at - TreatmentRow.reminder_minutes_before * literal_column("INTERVAL '1 minute'") <= now,
    )
