"""Compatibility imports. Auth contracts and adapters live in their own layers."""

from app.application.auth.ports import AuthRepository
from app.domain.auth.entities import AuthUser, new_auth_user
from app.infrastructure.persistence.memory.auth import InMemoryAuthRepository
from app.infrastructure.persistence.sqlalchemy.auth import SqlAlchemyAuthRepository

__all__ = ["AuthRepository", "AuthUser", "new_auth_user", "InMemoryAuthRepository", "SqlAlchemyAuthRepository"]
