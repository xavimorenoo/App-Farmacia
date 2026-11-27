from __future__ import annotations

from app.core.config import get_settings
from app.db.session import get_session_factory
from app.application.treatments.service import TreatmentApplicationService
from app.infrastructure.persistence.memory.treatments import (
    InMemoryTreatmentUnitOfWork,
    memory_treatment_store,
)
from app.infrastructure.persistence.sqlalchemy.treatments import SqlAlchemyTreatmentUnitOfWork
from app.repositories.auth_repository import (
    AuthRepository,
    InMemoryAuthRepository,
    SqlAlchemyAuthRepository,
)
from app.repositories.prescriptions_repository import (
    PrescriptionRepository,
    SqlAlchemyPrescriptionRepository,
)
from app.services.receta_repository import memory_prescription_repository
from app.repositories.push_repository import InMemoryPushRepository, PushRepository, SqlAlchemyPushRepository
from app.repositories.privacy_repository import (
    InMemoryPrivacyRepository,
    PrivacyRepository,
    SqlAlchemyPrivacyRepository,
)


memory_auth_repository = InMemoryAuthRepository()
_sql_auth_repository: SqlAlchemyAuthRepository | None = None
_sql_prescription_repository: SqlAlchemyPrescriptionRepository | None = None
memory_push_repository = InMemoryPushRepository()
_sql_push_repository: SqlAlchemyPushRepository | None = None
memory_privacy_repository = InMemoryPrivacyRepository()
_sql_privacy_repository: SqlAlchemyPrivacyRepository | None = None


def get_auth_repository() -> AuthRepository:
    global _sql_auth_repository
    session_factory = get_session_factory()
    if session_factory is not None:
        if _sql_auth_repository is None:
            _sql_auth_repository = SqlAlchemyAuthRepository(session_factory)
        return _sql_auth_repository
    if get_settings().allow_in_memory_repository:
        return memory_auth_repository
    raise RuntimeError(
        "DATABASE_URL es obligatorio. Usa PostgreSQL o activa ALLOW_IN_MEMORY_REPOSITORY solo para tests."
    )


def get_treatment_service() -> TreatmentApplicationService:
    session_factory = get_session_factory()
    if session_factory is not None:
        return TreatmentApplicationService(lambda: SqlAlchemyTreatmentUnitOfWork(session_factory))
    if get_settings().allow_in_memory_repository:
        return TreatmentApplicationService(lambda: InMemoryTreatmentUnitOfWork(memory_treatment_store))
    raise RuntimeError(
        "DATABASE_URL es obligatorio. Usa PostgreSQL o activa ALLOW_IN_MEMORY_REPOSITORY solo para tests."
    )


def get_prescription_repository() -> PrescriptionRepository:
    global _sql_prescription_repository
    session_factory = get_session_factory()
    if session_factory is not None:
        if _sql_prescription_repository is None:
            _sql_prescription_repository = SqlAlchemyPrescriptionRepository(session_factory)
        return _sql_prescription_repository
    if get_settings().allow_in_memory_repository:
        return memory_prescription_repository
    raise RuntimeError(
        "DATABASE_URL es obligatorio. Usa PostgreSQL o activa ALLOW_IN_MEMORY_REPOSITORY solo para tests."
    )


def get_push_repository() -> PushRepository:
    global _sql_push_repository
    session_factory = get_session_factory()
    if session_factory is not None:
        if _sql_push_repository is None:
            _sql_push_repository = SqlAlchemyPushRepository(session_factory)
        return _sql_push_repository
    if get_settings().allow_in_memory_repository:
        return memory_push_repository
    raise RuntimeError("DATABASE_URL es obligatorio para suscripciones push.")


def get_privacy_repository() -> PrivacyRepository:
    global _sql_privacy_repository
    session_factory = get_session_factory()
    if session_factory is not None:
        if _sql_privacy_repository is None:
            _sql_privacy_repository = SqlAlchemyPrivacyRepository(session_factory)
        return _sql_privacy_repository
    if get_settings().allow_in_memory_repository:
        return memory_privacy_repository
    raise RuntimeError("DATABASE_URL es obligatorio para preferencias de privacidad.")
