import pytest
from fastapi.testclient import TestClient

from app.api import recetas
from app.main import app
from app.schemas.receta import (
    PrescriptionItemDraft,
    PrescriptionOcrDraft,
    PrescriptionSourceType,
)
from app.services.prescription_extractor import extract_prescription_items
from app.services.receta_repository import clear_repository, count_confirmed_scans, save_draft


client = TestClient(app)


@pytest.fixture(autouse=True)
def clean_repository():
    clear_repository()
    yield
    clear_repository()


def test_ocr_endpoint_returns_editable_draft(monkeypatch):
    async def fake_process_prescription_upload(
        content, content_type, user_id, repository, source_type=None, *, rotation_degrees=0
    ):
        assert rotation_degrees == 0
        assert content == b"fake image"
        assert content_type == "image/png"
        assert user_id == "legacy-test-user"
        assert source_type == PrescriptionSourceType.camera
        return save_draft(
            PrescriptionOcrDraft(
                draft_id="draft-1",
                source_type=PrescriptionSourceType.camera,
                ocr_text="Medicamento: Amoxicilina 500 mg",
                items=[
                    PrescriptionItemDraft(
                        nombre_medicamento="Amoxicilina",
                        dosis="500 mg",
                        frecuencia="cada 8 horas",
                        duracion="7 dias",
                        instrucciones="Tomar con comida",
                        confidence=1,
                    )
                ],
                confidence=1,
            )
        )

    monkeypatch.setattr(recetas, "process_prescription_upload", fake_process_prescription_upload)

    response = client.post(
        "/api/recetas/ocr",
        data={"source_type": "camera"},
        files={"file": ("receta.png", b"fake image", "image/png")},
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["manual_review_status"] == "draft"
    assert payload["items"][0]["nombre_medicamento"] == "Amoxicilina"
    assert count_confirmed_scans() == 0


def test_extracts_structured_fields_from_example_text():
    text = """
    Medicamento: Amoxicilina
    Dosis: 500 mg
    Frecuencia: cada 8 horas
    Duracion: 7 dias
    Instrucciones: tomar con comida
    """

    items = extract_prescription_items(text)

    assert len(items) == 1
    assert items[0].nombre_medicamento == "Amoxicilina"
    assert items[0].dosis == "500 mg"
    assert items[0].frecuencia == "cada 8 horas"
    assert items[0].duracion == "7 dias"
    assert items[0].instrucciones == "tomar con comida"
    assert items[0].confidence == 1


def test_extracts_structured_fields_with_accents():
    text = """
    Fármaco: Ácido fólico
    Dosificación: 400 µg
    Pauta: una vez al día
    Duración: 30 días
    Indicaciones: tomar por la mañana
    """

    items = extract_prescription_items(text)

    assert items[0].nombre_medicamento == "Ácido fólico"
    assert items[0].dosis == "400 µg"
    assert items[0].frecuencia == "una vez al día"
    assert items[0].duracion == "30 días"
    assert items[0].instrucciones == "tomar por la mañana"


def test_draft_is_not_saved_as_confirmed_before_manual_review():
    save_draft(
        PrescriptionOcrDraft(
            draft_id="draft-2",
            source_type=PrescriptionSourceType.image,
            ocr_text="Medicamento: Ibuprofeno",
            items=[PrescriptionItemDraft(nombre_medicamento="Ibuprofeno", confidence=0.2)],
            confidence=0.2,
        )
    )

    assert count_confirmed_scans() == 0


def test_confirm_endpoint_saves_only_confirmed_items():
    save_draft(
        PrescriptionOcrDraft(
            draft_id="draft-3",
            source_type=PrescriptionSourceType.pdf,
            ocr_text="Medicamento: Ibuprofeno",
            items=[PrescriptionItemDraft(nombre_medicamento="Texto OCR sin revisar", confidence=0.2)],
            confidence=0.2,
        )
    )

    response = client.post(
        "/api/recetas/draft-3/confirmar",
        json={
            "review_confirmed": True,
            "items": [
                {
                    "nombre_medicamento": "Ibuprofeno",
                    "dosis": "600 mg",
                    "frecuencia": "cada 8 horas",
                    "duracion": "3 dias",
                    "instrucciones": "Tomar despues de las comidas",
                    "confidence": 1,
                }
            ],
        },
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["manual_review_status"] == "confirmed"
    assert payload["items"][0]["nombre_medicamento"] == "Ibuprofeno"
    assert payload["items"][0]["dosis"] == "600 mg"
    assert count_confirmed_scans() == 1
