from app.application.auth.rate_limit import AttemptBudget


class InMemoryAuthThrottle:
    def __init__(self):
        self.buckets = {}

    async def allow(self, budgets: list[AttemptBudget]) -> bool:
        allowed = True
        for budget in budgets:
            key = (budget.key, budget.bucket)
            self.buckets[key] = self.buckets.get(key, 0) + 1
            allowed = allowed and self.buckets[key] <= budget.limit
        return allowed
