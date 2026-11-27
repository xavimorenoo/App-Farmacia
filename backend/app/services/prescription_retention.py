import asyncio
import logging

from app.repositories.prescriptions_repository import PrescriptionRepository

logger = logging.getLogger(__name__)


async def maintain_prescription_drafts(repository: PrescriptionRepository, *, interval_seconds: float = 900) -> None:
    while True:
        try:
            await repository.purge_expired()
        except Exception:
            # Deliberately exclude SQL errors, identifiers and OCR content from logs.
            logger.warning("No se pudo limpiar el almacenamiento de borradores de receta.")
        await asyncio.sleep(interval_seconds)
