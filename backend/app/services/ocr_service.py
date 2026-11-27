import math
import os
import threading
import time
from contextlib import closing
from io import BytesIO
from pathlib import Path
from uuid import uuid4

import cv2
import numpy as np
import pytesseract
from PIL import Image, ImageOps, UnidentifiedImageError
from starlette.concurrency import run_in_threadpool

from app.infrastructure.documents.pdf import ProtectedPdfError, open_pdf
from app.repositories.prescriptions_repository import PrescriptionRepository
from app.schemas.receta import PrescriptionOcrDraft, PrescriptionSourceType
from app.services.prescription_extractor import extract_prescription_items


class OcrServiceError(RuntimeError):
    pass


class OcrServiceBusyError(OcrServiceError):
    pass


MAX_UPLOAD_BYTES = 10 * 1024 * 1024
MAX_PDF_PAGES = 5
MAX_IMAGE_PIXELS = 20_000_000
MAX_RENDER_PIXELS = 8_000_000
OCR_BUDGET_SECONDS = 60
TESSERACT_PAGE_TIMEOUT = 15
SUPPORTED_IMAGE_TYPES = {"image/jpeg", "image/png", "image/webp", "image/tiff", "image/bmp"}
SUPPORTED_IMAGE_FORMATS = ("JPEG", "PNG", "WEBP", "TIFF", "BMP")
LOCAL_TESSDATA_DIR = Path(__file__).resolve().parents[2] / "tessdata"
WINDOWS_TESSERACT_EXE = Path("C:/Program Files/Tesseract-OCR/tesseract.exe")
_slots = threading.BoundedSemaphore(2)

if os.getenv("TESSERACT_CMD"):
    pytesseract.pytesseract.tesseract_cmd = os.getenv("TESSERACT_CMD", "")
elif WINDOWS_TESSERACT_EXE.exists():
    pytesseract.pytesseract.tesseract_cmd = str(WINDOWS_TESSERACT_EXE)


async def process_prescription_upload(
    content: bytes,
    content_type: str | None,
    user_id: str,
    repository: PrescriptionRepository,
    source_type: PrescriptionSourceType | None = None,
    *,
    rotation_degrees: int = 0,
) -> PrescriptionOcrDraft:
    if rotation_degrees not in (0, 90, 180, 270):
        raise OcrServiceError("El giro debe ser 0, 90, 180 o 270 grados.")
    detected = _detect_source_type(content_type)
    if (
        source_type == PrescriptionSourceType.manual
        or (source_type == PrescriptionSourceType.pdf and detected != source_type)
        or (detected == PrescriptionSourceType.pdf and source_type not in (None, detected))
    ):
        raise OcrServiceError("El origen no corresponde al archivo de receta.")
    ocr_text, warnings = await run_in_threadpool(_scan_document, content, content_type, rotation_degrees)
    if rotation_degrees:
        warnings.append(f"Giro manual aplicado: {rotation_degrees} grados en sentido horario.")
    items = extract_prescription_items(ocr_text)
    if any(not item.nombre_medicamento or not item.dosis for item in items):
        warnings.append(
            "Faltan medicamentos o dosis. No se deducen de la concentracion del producto; completa los campos desde tu receta."
        )
    if any(item.confidence < 0.8 for item in items):
        warnings.append(
            "La cobertura de campos es baja. Revisa el texto original y todos los campos, incluidos los no detectados."
        )
    if len(items) > 20:
        raise OcrServiceError(
            "Hay demasiados medicamentos para revisar juntos. Divide la receta en archivos mas pequenos."
        )
    draft = PrescriptionOcrDraft(
        draft_id=str(uuid4()),
        source_type=source_type or detected,
        ocr_text=ocr_text,
        items=items,
        confidence=round(sum(item.confidence for item in items) / len(items), 2),
        warnings=warnings,
    )
    return await repository.save_draft(user_id, draft)


def _scan_document(content: bytes, content_type: str | None, rotation_degrees: int = 0) -> tuple[str, list[str]]:
    if not _slots.acquire(blocking=False):
        raise OcrServiceBusyError("El OCR esta ocupado. Espera unos segundos e intentalo de nuevo.")
    images: list[Image.Image] = []
    try:
        deadline = time.monotonic() + OCR_BUDGET_SECONDS
        images = _load_images(content, content_type)
        text_parts = []
        for image in images:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise OcrServiceError(
                    "La receta tardo demasiado en procesarse. Divide el archivo o usa una imagen mas clara."
                )
            with preprocess_image(image, rotation_degrees=rotation_degrees) as preprocessed:
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    raise OcrServiceError("La receta tardo demasiado en procesarse.")
                text_parts.append(_run_tesseract(preprocessed, timeout=min(TESSERACT_PAGE_TIMEOUT, remaining)))
        text = "\n\f\n".join(part.strip() for part in text_parts).strip()
        if len(text) > 100_000:
            raise OcrServiceError("La receta contiene demasiado texto. Divide el documento.")
        warnings = [f"PDF procesado completo: {len(images)} paginas."] if content_type == "application/pdf" else []
        if not text:
            warnings.append("No se detecto texto en la receta. Revisa la imagen o introduce los datos manualmente.")
        return text, warnings
    finally:
        for image in images:
            image.close()
        _slots.release()


def preprocess_image(image: Image.Image, *, rotation_degrees: int = 0) -> Image.Image:
    normalized = ImageOps.exif_transpose(image).convert("RGB")
    try:
        if rotation_degrees:
            rotated = normalized.rotate(-rotation_degrees, expand=True)
            normalized.close()
            normalized = rotated
        normalized.thumbnail((2500, 2500), Image.Resampling.LANCZOS)
        with ImageOps.grayscale(normalized) as grayscale, ImageOps.autocontrast(grayscale) as contrasted:
            array = np.array(contrasted)
        denoised = cv2.fastNlMeansDenoising(array, h=10)
        thresholded = cv2.adaptiveThreshold(denoised, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C, cv2.THRESH_BINARY, 31, 11)
        return Image.fromarray(thresholded)
    finally:
        normalized.close()


def _run_tesseract(image: Image.Image, *, timeout: float = TESSERACT_PAGE_TIMEOUT) -> str:
    try:
        return pytesseract.image_to_string(image, lang="spa", config=_tesseract_config(), timeout=timeout)
    except pytesseract.TesseractNotFoundError as exc:
        raise OcrServiceError(
            "Tesseract OCR no esta instalado o no esta en PATH. Instala Tesseract y el paquete de idioma espanol."
        ) from exc
    except pytesseract.TesseractError as exc:
        raise OcrServiceError(
            "Tesseract no pudo procesar la receta. Comprueba el idioma espanol o usa una imagen mas clara."
        ) from exc
    except RuntimeError as exc:
        raise OcrServiceError(
            "El OCR supero el tiempo de espera. Divide la receta o introduce los datos manualmente."
        ) from exc


def _tesseract_config() -> str:
    tessdata_dir = os.getenv("TESSDATA_DIR")
    if tessdata_dir:
        return f'--tessdata-dir "{tessdata_dir}"'
    if Path("tessdata/spa.traineddata").exists():
        return "--tessdata-dir tessdata"
    if (LOCAL_TESSDATA_DIR / "spa.traineddata").exists():
        return f'--tessdata-dir "{LOCAL_TESSDATA_DIR}"'
    return ""


def _detect_source_type(content_type: str | None) -> PrescriptionSourceType:
    return PrescriptionSourceType.pdf if content_type == "application/pdf" else PrescriptionSourceType.image


def _load_images(content: bytes, content_type: str | None) -> list[Image.Image]:
    if not content or len(content) > MAX_UPLOAD_BYTES:
        raise OcrServiceError("El archivo esta vacio o supera 10 MB.")
    if content_type == "application/pdf":
        return _load_pdf_images(content)
    if content_type in SUPPORTED_IMAGE_TYPES:
        return [_load_image(content)]
    raise OcrServiceError("Formato no soportado. Usa JPEG, PNG, WEBP, TIFF, BMP o PDF; HEIC no esta soportado.")


def _load_image(content: bytes) -> Image.Image:
    try:
        with Image.open(BytesIO(content), formats=SUPPORTED_IMAGE_FORMATS) as image:
            if image.width * image.height > MAX_IMAGE_PIXELS:
                raise OcrServiceError("La imagen tiene demasiados pixeles. Reduce su resolucion antes de subirla.")
            if getattr(image, "n_frames", 1) > 1:
                raise OcrServiceError("Las imagenes animadas o multipagina no estan soportadas. Usa un PDF.")
            image.load()
            return image.copy()
    except (UnidentifiedImageError, OSError, ValueError, Image.DecompressionBombError) as exc:
        raise OcrServiceError("No se pudo leer la imagen de la receta. Usa una foto valida en JPEG o PNG.") from exc


def _load_pdf_images(content: bytes) -> list[Image.Image]:
    images: list[Image.Image] = []
    try:
        with open_pdf(content) as document:
            if not 1 <= len(document) <= MAX_PDF_PAGES:
                raise OcrServiceError(
                    f"El PDF debe tener entre 1 y {MAX_PDF_PAGES} paginas. Dividelo; no se omitiran paginas automaticamente."
                )
            for page in document:
                with closing(page):
                    width, height = page.get_size()
                    _validate_pdf_page_size(width, height)
                    with closing(page.render(scale=2, rev_byteorder=True)) as bitmap, bitmap.to_pil() as image:
                        images.append(image.convert("RGB"))
        return images
    except Exception as exc:
        for image in images:
            image.close()
        if isinstance(exc, OcrServiceError):
            raise
        if isinstance(exc, ProtectedPdfError):
            raise OcrServiceError("El PDF tiene contrasena. Sube una copia desbloqueada.") from exc
        raise OcrServiceError("No se pudo leer el PDF de la receta.") from exc


def _validate_pdf_page_size(width: float, height: float) -> None:
    if not (
        math.isfinite(width)
        and math.isfinite(height)
        and 0 < width <= MAX_RENDER_PIXELS / 2
        and 0 < height <= MAX_RENDER_PIXELS / 2
        and math.ceil(width * 2) * math.ceil(height * 2) <= MAX_RENDER_PIXELS
    ):
        raise OcrServiceError("Una pagina del PDF es demasiado grande para procesarla. Reduce su tamano.")
