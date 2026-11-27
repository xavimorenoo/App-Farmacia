from datetime import UTC, datetime

from sqlalchemy.dialects.postgresql import insert

from app.application.auth.rate_limit import AttemptBudget
from app.db.models import AuthAttemptRow


class SqlAlchemyAuthThrottle:
    def __init__(self, session_factory):
        self._sessions = session_factory

    async def allow(self, budgets: list[AttemptBudget]) -> bool:
        allowed = True
        # Independent transaction: failed authentication must not roll back its budget.
        async with self._sessions() as session, session.begin():
            for budget in sorted(budgets, key=lambda value: (value.key, value.bucket)):
                count = await session.scalar(
                    insert(AuthAttemptRow)
                    .values(
                        key=budget.key,
                        bucket=budget.bucket,
                        attempts=1,
                        expires_at=datetime.fromtimestamp(budget.expires_at, UTC),
                    )
                    .on_conflict_do_update(
                        index_elements=["key", "bucket"], set_={"attempts": AuthAttemptRow.attempts + 1}
                    )
                    .returning(AuthAttemptRow.attempts)
                )
                allowed = allowed and count <= budget.limit
        return allowed
