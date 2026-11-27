import asyncio
import logging
from datetime import UTC, datetime

from app.infrastructure.persistence.sqlalchemy.account_retention import purge_account_metadata

logger = logging.getLogger(__name__)


async def maintain_account_metadata(sessions, interval_seconds=3600):
    while True:
        try:
            await purge_account_metadata(sessions, datetime.now(UTC))
        except Exception:
            logger.warning("account_metadata_retention_failed")
        await asyncio.sleep(interval_seconds)
