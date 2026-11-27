import json
import logging

from fastapi import APIRouter, Depends
from fastapi.responses import StreamingResponse

from app.api.dependencies import current_user
from app.api.chat_limits import admit_chat, chat_slot
from app.application.treatments.service import TreatmentApplicationService
from app.repositories.auth_repository import AuthUser
from app.repositories.registry import get_treatment_service
from app.schemas.chat import ChatRequest
from app.services.chat_service import ChatServiceError, stream_chat


router = APIRouter()
logger = logging.getLogger(__name__)


@router.post("/stream")
async def chat_stream(
    payload: ChatRequest,
    user: AuthUser = Depends(current_user),
    treatment_service: TreatmentApplicationService = Depends(get_treatment_service),
) -> StreamingResponse:
    await admit_chat(user)

    async def events():
        try:
            async with chat_slot(user):
                async for event in stream_chat(payload, user, treatment_service):
                    yield event
        except ChatServiceError as exc:
            yield f"event: error\ndata: {json.dumps({'message': str(exc)}, ensure_ascii=False)}\n\n"
        except Exception as exc:
            logger.warning("chat_stream_failed kind=%s", type(exc).__name__)
            yield 'event: error\ndata: {"message":"No se pudo completar la consulta. Intentalo de nuevo."}\n\n'

    return StreamingResponse(
        events(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no"},
    )
