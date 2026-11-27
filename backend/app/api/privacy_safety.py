import logging

from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

logger = logging.getLogger(__name__)


def install_privacy_safety(app):
    @app.exception_handler(RequestValidationError)
    async def safe_validation(_request, exception):
        # Default validation errors include input values: passwords, OCR and medical fields.
        errors = [{key: item[key] for key in ("loc", "msg", "type")} for item in exception.errors()]
        return JSONResponse({"detail": errors}, status_code=422, headers={"Cache-Control": "no-store"})

    @app.middleware("http")
    async def safe_failures(request, call_next):
        try:
            return await call_next(request)
        except Exception as exception:
            # SQL/SMTP exceptions may include parameters or secrets. Do not log their repr/traceback.
            logger.error("request_failed kind=%s", type(exception).__name__)
            return JSONResponse(
                {"detail": "No se pudo completar la operacion. Intentalo de nuevo."},
                status_code=500,
                headers={"Cache-Control": "no-store"},
            )
