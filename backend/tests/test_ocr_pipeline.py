import asyncio
import os
import threading
from datetime import UTC, datetime, timedelta
from io import BytesIO
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient
from pdf_fixtures import synthetic_pdf
from PIL import Image

from app.api import recetas
from app.main import app
from app.repositories.prescriptions_repository import InMemoryPrescriptionRepository, PrescriptionConflictError
from app.schemas.receta import PrescriptionItemDraft, PrescriptionOcrDraft, PrescriptionSourceType
from app.services import ocr_service
from app.services.prescription_extractor import extract_prescription_items


def image_bytes():
    stream = BytesIO()
    with Image.new("RGB", (64, 64), "white") as image:
        image.save(stream, format="PNG")
    return stream.getvalue()


def pdf_bytes(pages=4, *, password=None):
    return synthetic_pdf(
        [
            [
                (
                    45,
                    782,
                    f"PRUEBA SINTETICA - NO ES UNA RECETA\nMedicamento: Prueba {number + 1}\nDosis: dato de prueba\nFrecuencia: pauta de prueba\nDuracion: periodo de prueba\nInstrucciones: instrucciones de prueba",
                )
            ]
            for number in range(pages)
        ],
        password=password,
    )


@pytest.mark.asyncio
async def test_blank_scan_stays_an_unconfirmed_editable_draft(monkeypatch):
    monkeypatch.setattr(ocr_service, "_run_tesseract", lambda *_args, **_kwargs: "")
    repository = InMemoryPrescriptionRepository()
    draft = await ocr_service.process_prescription_upload(image_bytes(), "image/png", "owner", repository)
    assert draft.manual_review_status == "draft"
    assert draft.confidence == 0
    assert draft.items[0].nombre_medicamento is None
    assert any("No se detecto texto" in value for value in draft.warnings)
    assert not await repository.is_confirmed("owner", draft.draft_id)


@pytest.mark.asyncio
async def test_four_page_pdf_processes_every_page_and_preserves_accents(monkeypatch):
    calls = []

    def text(_image, **kwargs):
        calls.append(kwargs)
        return f"Fármaco: Prueba {len(calls)}\nDosificación: dato\nPauta: una vez al día\nDuración: período\nIndicaciones: por la mañana"

    monkeypatch.setattr(ocr_service, "_run_tesseract", text)
    draft = await ocr_service.process_prescription_upload(
        pdf_bytes(), "application/pdf", "owner", InMemoryPrescriptionRepository()
    )
    assert len(calls) == len(draft.items) == 4
    assert draft.items[3].frecuencia == "una vez al día"
    assert "PDF procesado completo: 4 paginas." in draft.warnings
    assert all(call["timeout"] <= 15 for call in calls)


def test_exif_rotation_and_contrast_preprocessing():
    with Image.new("RGB", (40, 60), (180, 185, 190)) as image:
        image.getexif()[274] = 6
        with ocr_service.preprocess_image(image) as processed:
            assert processed.size == (60, 40)
            assert processed.mode == "L"
            assert set(processed.getdata()) <= {0, 255}


def test_manual_rotation_and_pdf_rotation_metadata():
    with Image.new("RGB", (40, 60), "white") as image:
        with ocr_service.preprocess_image(image, rotation_degrees=90) as rotated:
            assert rotated.size == (60, 40)
    content = synthetic_pdf([[]], size=(150, 200), rotation=90)
    images = ocr_service._load_pdf_images(content)
    try:
        assert images[0].size == (400, 300)
    finally:
        for image in images:
            image.close()


def test_jpeg_exif_orientation_survives_loading_before_preprocessing():
    content = BytesIO()
    with Image.new("RGB", (40, 60), "white") as original:
        original.getexif()[274] = 6
        original.save(content, format="JPEG", exif=original.getexif())
    with ocr_service._load_image(content.getvalue()) as loaded:
        with ocr_service.preprocess_image(loaded) as processed:
            assert processed.size == (60, 40)


@pytest.mark.parametrize(
    "content, content_type", [(b"invalid", "image/png"), (b"invalid", "application/pdf"), (b"invalid", "image/heic")]
)
def test_invalid_or_unsupported_files_are_controlled(content, content_type):
    with pytest.raises(ocr_service.OcrServiceError):
        ocr_service._scan_document(content, content_type)


def test_allowed_mime_does_not_enable_a_gif_decoder():
    content = BytesIO()
    with Image.new("RGB", (16, 16), "white") as image:
        image.save(content, format="GIF")
    with pytest.raises(ocr_service.OcrServiceError, match="No se pudo leer la imagen"):
        ocr_service._load_images(content.getvalue(), "image/png")


def test_over_limit_pdf_is_rejected_without_partial_processing():
    with pytest.raises(ocr_service.OcrServiceError, match="entre 1 y 5"):
        ocr_service._load_pdf_images(pdf_bytes(6))


@pytest.mark.parametrize("password", ["fixture-user", ""])
def test_encrypted_pdf_is_rejected_without_partial_processing(password):
    with pytest.raises(ocr_service.OcrServiceError, match="contrasena"):
        ocr_service._load_pdf_images(pdf_bytes(1, password=password))


def test_pixel_limits_apply_before_image_decode_or_pdf_raster(monkeypatch):
    monkeypatch.setattr(ocr_service, "MAX_IMAGE_PIXELS", 10)
    monkeypatch.setattr(ocr_service, "MAX_RENDER_PIXELS", 10)
    with pytest.raises(ocr_service.OcrServiceError, match="pixeles"):
        ocr_service._load_image(image_bytes())
    with pytest.raises(ocr_service.OcrServiceError, match="demasiado grande"):
        ocr_service._load_pdf_images(pdf_bytes(1))


def test_timeout_closes_images_and_never_returns_a_partial_draft(monkeypatch):
    image = Image.new("RGB", (40, 40), "white")
    monkeypatch.setattr(ocr_service, "_load_images", lambda *_args: [image])

    def timeout(*_args, **_kwargs):
        raise RuntimeError("simulated timeout")

    monkeypatch.setattr(ocr_service.pytesseract, "image_to_string", timeout)
    with pytest.raises(ocr_service.OcrServiceError, match="tiempo"):
        ocr_service._scan_document(b"fixture", "image/png")
    with pytest.raises(ValueError):
        image.getpixel((0, 0))


def test_busy_ocr_rejects_instead_of_blocking_other_threads():
    assert ocr_service._slots.acquire(blocking=False)
    assert ocr_service._slots.acquire(blocking=False)
    try:
        with pytest.raises(ocr_service.OcrServiceBusyError):
            ocr_service._scan_document(b"fixture", "image/png")
    finally:
        ocr_service._slots.release()
        ocr_service._slots.release()


@pytest.mark.asyncio
async def test_ocr_runs_outside_the_request_event_loop(monkeypatch):
    main_thread = threading.get_ident()

    def scan(*_args):
        assert threading.get_ident() != main_thread
        return "Medicamento: Prueba\nDosis: dato confirmado", []

    monkeypatch.setattr(ocr_service, "_scan_document", scan)
    draft = await ocr_service.process_prescription_upload(
        b"fixture", "image/png", "owner", InMemoryPrescriptionRepository()
    )
    assert draft.items[0].nombre_medicamento == "Prueba"


@pytest.mark.asyncio
@pytest.mark.parametrize("content, status", [(b"", 422), (b"x" * 17, 413)])
async def test_upload_read_is_bounded_and_closed_on_errors(monkeypatch, content, status):
    monkeypatch.setattr(recetas, "MAX_UPLOAD_BYTES", 16)
    file = SimpleNamespace(read=AsyncMock(return_value=content), close=AsyncMock(), content_type="image/png")
    with pytest.raises(HTTPException) as error:
        await recetas.ocr_receta(
            file=file,
            source_type=None,
            rotation_degrees=0,
            user=SimpleNamespace(id="owner"),
            repository=InMemoryPrescriptionRepository(),
        )
    assert error.value.status_code == status
    file.read.assert_awaited_once_with(17)
    file.close.assert_awaited_once()


@pytest.mark.asyncio
async def test_confirmation_is_immutable_idempotent_and_user_scoped_with_expiry():
    now = datetime(2030, 1, 1, tzinfo=UTC)
    repository = InMemoryPrescriptionRepository(clock=lambda: now)
    draft = PrescriptionOcrDraft(
        draft_id="fixture",
        source_type=PrescriptionSourceType.image,
        ocr_text="RAW",
        items=[PrescriptionItemDraft(nombre_medicamento="Sin revisar", confidence=0.2)],
        confidence=0.2,
    )
    await repository.save_draft("alice", draft)
    reviewed = [PrescriptionItemDraft(nombre_medicamento="Revisado", dosis="dato confirmado", confidence=0.2)]
    assert await repository.confirm_draft("bob", "fixture", reviewed) is None
    confirmed = await repository.confirm_draft("alice", "fixture", reviewed)
    assert await repository.confirm_draft("alice", "fixture", reviewed) == confirmed
    assert repository.drafts[("alice", "fixture")].ocr_text == ""
    assert repository.drafts[("alice", "fixture")].items[0].nombre_medicamento == "Revisado"
    with pytest.raises(PrescriptionConflictError):
        await repository.confirm_draft("alice", "fixture", [reviewed[0].model_copy(update={"dosis": "otro dato"})])
    await repository.save_draft("alice", draft.model_copy(update={"draft_id": "expired"}))
    now += timedelta(hours=25)
    assert await repository.confirm_draft("alice", "expired", reviewed) is None
    assert await repository.is_confirmed("alice", "fixture")
    assert not await repository.is_confirmed("bob", "fixture")


@pytest.mark.asyncio
async def test_retention_loop_retries_with_no_medical_error_in_logs(caplog):
    from app.services.prescription_retention import maintain_prescription_drafts

    repository = SimpleNamespace(purge_expired=AsyncMock(side_effect=[RuntimeError("PRIVATE MEDICAL TEXT"), 0]))
    task = asyncio.create_task(maintain_prescription_drafts(repository, interval_seconds=0.01))
    try:
        await asyncio.sleep(0.04)
        assert repository.purge_expired.await_count >= 2
        assert "PRIVATE MEDICAL TEXT" not in caplog.text
    finally:
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task


def test_confirm_requires_explicit_review_and_ocr_treatment_requires_a_confirmed_recipe():
    client = TestClient(app)
    draft = client.post(
        "/api/recetas/manual", json={"items": [{"nombre_medicamento": "Prueba", "dosis": "dato", "confidence": 0}]}
    ).json()
    items = draft["items"]
    assert client.post(f"/api/recetas/{draft['draft_id']}/confirmar", json={"items": items}).status_code == 422
    treatment = {
        "medicine_name": "Prueba",
        "dosage_text": "dato",
        "start_date": "2030-01-01",
        "end_date": "2030-01-01",
        "frequency_type": "specific_times",
        "specific_times": ["08:00"],
        "source": "ocr",
        "prescription_draft_id": draft["draft_id"],
    }
    assert client.post("/api/treatments", json=treatment).status_code == 422
    assert (
        client.post(
            f"/api/recetas/{draft['draft_id']}/confirmar", json={"items": items, "review_confirmed": True}
        ).status_code
        == 200
    )
    assert client.post("/api/treatments", json=treatment).status_code == 201


def test_numbered_blocks_and_combining_accents_do_not_lose_names():
    items = extract_prescription_items(
        "1. Fármaco: Ácido fólico\nDosis: dato\n2. Medicamento: Otra prueba\nDosis: otro dato"
    )
    assert [item.nombre_medicamento for item in items] == ["Ácido fólico", "Otra prueba"]
    assert items[0].instrucciones is None


def test_concentration_label_does_not_become_a_second_medicine_or_dose():
    items = extract_prescription_items("Medicamento: Prueba\nConcentración: 500 mg\nFrecuencia: pauta de prueba")
    assert len(items) == 1
    assert items[0].nombre_medicamento == "Prueba"
    assert items[0].dosis is None


def test_ambiguous_doses_are_left_empty_rather_than_using_the_last_one():
    item = extract_prescription_items("Medicamento: Prueba\nDosis: dato A\nDosis: dato B")[0]
    assert item.nombre_medicamento == "Prueba"
    assert item.dosis is None


@pytest.mark.asyncio
async def test_real_spanish_tesseract_with_a_synthetic_pdf():
    if os.getenv("RUN_REAL_OCR") != "1":
        pytest.skip("RUN_REAL_OCR=1 activa Tesseract real; recomendado en Docker.")
    content = synthetic_pdf(
        [
            [
                (
                    45,
                    782,
                    "PRUEBA SINTETICA - NO ES UNA RECETA\nFármaco: Ácido fólico\nDosificación: DATO FICTICIO\nPauta: una vez al día\nDuración: período ficticio\nIndicaciones: por la mañana",
                )
            ]
        ],
        font_size=18,
    )
    draft = await ocr_service.process_prescription_upload(
        content, "application/pdf", "owner", InMemoryPrescriptionRepository()
    )
    assert draft.items[0].nombre_medicamento == "Ácido fólico"
    assert draft.items[0].frecuencia == "una vez al día"
    assert draft.manual_review_status == "draft"
