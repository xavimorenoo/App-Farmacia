from fastapi.testclient import TestClient
from pdf_fixtures import synthetic_pdf

from app.main import app
from app.schemas.receta import PrescriptionItemDraft, PrescriptionOcrDraft, PrescriptionSourceType
from app.services.ocr_service import _load_pdf_images
from app.services.prescription_extractor import extract_prescription_items
from app.services.receta_repository import save_draft


def test_separates_multiple_medicines_without_mixing_their_fields():
    text = """Medicamento: Prueba A
Dosis: dosis A
Frecuencia: pauta A
Duracion: periodo A
Instrucciones: instrucciones A
Medicamento: Prueba B
Dosis: dosis B
Frecuencia: pauta B
Duracion: periodo B
Instrucciones: instrucciones B"""
    items = extract_prescription_items(text)
    assert [item.nombre_medicamento for item in items] == ["Prueba A", "Prueba B"]
    assert items[0].dosis == "dosis A"
    assert items[1].duracion == "periodo B"


def test_patient_header_is_not_a_medicine_or_an_instruction():
    items = extract_prescription_items("Paciente: Persona ficticia\nFecha: 01/01/2030\nReceta incompleta")
    assert all(item.nombre_medicamento is None and item.instrucciones is None for item in items)


def test_medicine_strength_is_not_automatically_used_as_the_administered_dose():
    item = extract_prescription_items("Medicamento: Prueba 500 mg\nFrecuencia: pauta de prueba")[0]
    assert item.nombre_medicamento == "Prueba 500 mg"
    assert item.dosis is None


def test_pdf_four_pages_is_not_silently_truncated():
    content = synthetic_pdf([[]] * 4, size=(150, 200))
    images = _load_pdf_images(content)
    try:
        assert len(images) == 4
    finally:
        for image in images:
            image.close()


def test_empty_confirmation_is_rejected():
    save_draft(
        PrescriptionOcrDraft(
            draft_id="empty-review",
            source_type=PrescriptionSourceType.image,
            ocr_text="Texto de prueba",
            items=[PrescriptionItemDraft(confidence=0)],
            confidence=0,
        )
    )
    response = TestClient(app).post(
        "/api/recetas/empty-review/confirmar",
        json={
            "review_confirmed": True,
            "items": [{"nombre_medicamento": " ", "dosis": "", "confidence": 0}],
        },
    )
    assert response.status_code == 422
