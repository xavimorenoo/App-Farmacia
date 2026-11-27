from app.db.models import NotificationDeliveryRow
from app.workers.notification_worker import GENERIC_PAYLOAD


def test_push_payload_is_generic_and_contains_no_medical_identifiers():
    normalized = GENERIC_PAYLOAD.casefold()
    assert "toma pendiente" in normalized
    assert "medicine" not in normalized
    assert "medicamento" not in normalized
    assert "dose_id" not in normalized
    assert "user_id" not in normalized
    assert "/hoy" in normalized


def test_delivery_schema_prevents_duplicate_pushes_per_subscription():
    unique_sets = {
        tuple(column.name for column in constraint.columns)
        for constraint in NotificationDeliveryRow.__table__.constraints
        if hasattr(constraint, "columns")
    }
    assert ("dose_id", "subscription_id") in unique_sets
