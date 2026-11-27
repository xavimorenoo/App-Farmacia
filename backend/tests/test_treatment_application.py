import ast
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from unittest.mock import AsyncMock

import pytest
from fastapi.testclient import TestClient

from app.application.treatments.service import TreatmentApplicationService, TreatmentConflictError, TreatmentInput
from app.domain.treatments.entities import FrequencyType, TreatmentSource, TreatmentStatus
from app.infrastructure.persistence.memory.treatments import (
    InMemoryTreatmentUnitOfWork,
    MemoryTreatmentStore,
)
from app.main import app


FIXED_NOW = datetime(2030, 1, 1, 10, 0, tzinfo=UTC)


def _input(**overrides) -> TreatmentInput:
    values = {
        "medicine_name": "Medicamento confirmado",
        "nregistro": "12345",
        "dosage_text": "1 comprimido",
        "instructions": "Seguir la pauta",
        "start_date": date(2030, 1, 2),
        "end_date": date(2030, 1, 2),
        "frequency_type": FrequencyType.specific_times,
        "frequency_value": None,
        "times_per_day": None,
        "specific_times": ["08:00", "20:00"],
        "status": TreatmentStatus.active,
        "source": TreatmentSource.manual,
        "reminder_enabled": True,
        "reminder_minutes_before": 10,
        "timezone": "Europe/Madrid",
    }
    values.update(overrides)
    return TreatmentInput(**values)


def _service(store: MemoryTreatmentStore) -> TreatmentApplicationService:
    counter = iter(f"id-{index}" for index in range(100))
    return TreatmentApplicationService(
        lambda: InMemoryTreatmentUnitOfWork(store),
        clock=lambda: FIXED_NOW,
        id_factory=lambda: next(counter),
    )


@pytest.mark.asyncio
async def test_offline_taken_preserves_occurrence_and_replays_original_response():
    service = _service(MemoryTreatmentStore())
    created = await service.create_treatment(_input(), "user-1")
    dose = created.doses[0]
    occurred = FIXED_NOW - timedelta(hours=2)
    arguments = dict(notes=None, expected_version=1, idempotency_key="offline", occurred_at=occurred)
    saved = await service.mark_dose(dose.id, "taken", "user-1", **arguments)
    assert saved.taken_at == occurred
    assert saved.updated_at == FIXED_NOW
    assert await service.mark_dose(dose.id, "taken", "user-1", **arguments) == saved
    with pytest.raises(TreatmentConflictError):
        await service.mark_dose(
            dose.id, "taken", "user-1", **{**arguments, "occurred_at": occurred - timedelta(minutes=1)}
        )


@pytest.mark.asyncio
async def test_offline_future_or_naive_occurrence_does_not_change_dose():
    store = MemoryTreatmentStore()
    service = _service(store)
    created = await service.create_treatment(_input(), "user-1")
    dose = created.doses[0]
    for occurred in [FIXED_NOW + timedelta(minutes=6), FIXED_NOW.replace(tzinfo=None)]:
        with pytest.raises(TreatmentConflictError):
            await service.mark_dose(
                dose.id,
                "taken",
                "user-1",
                notes=None,
                expected_version=1,
                idempotency_key="bad-time",
                occurred_at=occurred,
            )
        assert store.doses[dose.id].version == 1
        assert store.idempotency_records == {}


@pytest.mark.asyncio
async def test_create_rolls_back_treatment_when_dose_insert_fails():
    store = MemoryTreatmentStore()
    unit = InMemoryTreatmentUnitOfWork(store)
    unit.doses.add_many = AsyncMock(side_effect=RuntimeError("simulated dose failure"))
    service = TreatmentApplicationService(
        lambda: unit,
        clock=lambda: FIXED_NOW,
        id_factory=lambda: "generated-id",
    )

    with pytest.raises(RuntimeError, match="simulated dose failure"):
        await service.create_treatment(_input(), "user-1")

    assert store.treatments == {}
    assert store.doses == {}


@pytest.mark.asyncio
async def test_update_rolls_back_treatment_and_deleted_doses_when_regeneration_fails():
    store = MemoryTreatmentStore()
    service = _service(store)
    created = await service.create_treatment(_input(), "user-1")
    original_treatment = created.treatment
    original_doses = dict(store.doses)
    unit = InMemoryTreatmentUnitOfWork(store)
    unit.doses.add_many = AsyncMock(side_effect=RuntimeError("simulated regeneration failure"))
    failing_service = TreatmentApplicationService(
        lambda: unit,
        clock=lambda: FIXED_NOW,
        id_factory=lambda: "replacement-id",
    )

    with pytest.raises(RuntimeError, match="simulated regeneration failure"):
        await failing_service.update_treatment(
            original_treatment.id,
            {"specific_times": ["09:00", "21:00"]},
            "user-1",
            expected_version=1,
        )

    assert store.treatments[original_treatment.id] == original_treatment
    assert store.doses == original_doses


@pytest.mark.asyncio
async def test_dose_change_rolls_back_when_idempotency_record_fails():
    store = MemoryTreatmentStore()
    service = _service(store)
    created = await service.create_treatment(_input(), "user-1")
    dose = created.doses[0]
    unit = InMemoryTreatmentUnitOfWork(store)
    unit.idempotency.add = AsyncMock(side_effect=RuntimeError("simulated idempotency failure"))
    failing_service = TreatmentApplicationService(lambda: unit, clock=lambda: FIXED_NOW)

    with pytest.raises(RuntimeError, match="simulated idempotency failure"):
        await failing_service.mark_dose(
            dose.id,
            "taken",
            "user-1",
            notes=None,
            expected_version=dose.version,
            idempotency_key="same-request",
        )

    assert store.doses[dose.id] == dose
    assert store.idempotency_records == {}


def test_idempotency_replays_same_response_and_rejects_other_action_or_resource():
    client = TestClient(app)
    tomorrow = date.today() + timedelta(days=1)
    payload = {
        "medicine_name": "Ibuprofeno",
        "dosage_text": "1 comprimido",
        "start_date": tomorrow.isoformat(),
        "end_date": tomorrow.isoformat(),
        "frequency_type": "specific_times",
        "specific_times": ["08:00", "20:00"],
        "timezone": "Europe/Madrid",
    }
    created = client.post("/api/treatments", json=payload).json()
    first_id, second_id = (item["id"] for item in created["doses"])
    headers = {"Idempotency-Key": "dose-operation-1"}

    first = client.patch(f"/api/doses/{first_id}/taken", headers=headers, json={})
    replay = client.patch(f"/api/doses/{first_id}/taken", headers=headers, json={})
    other_action = client.patch(f"/api/doses/{first_id}/pending", headers=headers, json={})
    other_resource = client.patch(f"/api/doses/{second_id}/taken", headers=headers, json={})

    assert first.status_code == 200
    assert replay.status_code == 200
    assert replay.json() == first.json()
    assert other_action.status_code == 409
    assert other_resource.status_code == 409


def test_invalid_schedule_patch_does_not_change_persisted_treatment_or_doses():
    client = TestClient(app)
    tomorrow = date.today() + timedelta(days=1)
    payload = {
        "medicine_name": "Ibuprofeno",
        "dosage_text": "1 comprimido",
        "start_date": tomorrow.isoformat(),
        "end_date": tomorrow.isoformat(),
        "frequency_type": "specific_times",
        "specific_times": ["08:00", "20:00"],
        "timezone": "Europe/Madrid",
    }
    created = client.post("/api/treatments", json=payload).json()
    treatment_id = created["treatment"]["id"]

    response = client.patch(f"/api/treatments/{treatment_id}", json={"specific_times": ["25:00"]})
    persisted = client.get(f"/api/treatments/{treatment_id}")
    daily = client.get("/api/doses", params={"date": tomorrow.isoformat()})

    assert response.status_code == 422
    assert persisted.json()["specific_times"] == ["08:00", "20:00"]
    assert len(daily.json()) == 2


def test_domain_and_application_dependency_direction():
    backend_root = Path(__file__).parents[1] / "app"
    forbidden_domain = ("fastapi", "pydantic", "sqlalchemy", "httpx", "app.application", "app.infrastructure")
    forbidden_application = ("fastapi", "sqlalchemy", "httpx", "app.api", "app.infrastructure")

    for root, forbidden in (
        (backend_root / "domain", forbidden_domain),
        (backend_root / "application", forbidden_application),
    ):
        for path in root.rglob("*.py"):
            tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
            imports = []
            for node in ast.walk(tree):
                if isinstance(node, ast.Import):
                    imports.extend(alias.name for alias in node.names)
                elif isinstance(node, ast.ImportFrom) and node.module:
                    imports.append(node.module)
            assert not any(
                imported == prefix or imported.startswith(f"{prefix}.") for imported in imports for prefix in forbidden
            ), f"Dependencia no permitida en {path}: {imports}"
