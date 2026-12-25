import time
from collections import defaultdict, deque


class LimitError(Exception):
    def __init__(self, message, status_code=429):
        super().__init__(message)
        self.status_code = status_code


class TenantLimiter:
    """Per-tenant request rate and daily token budget, all keyed by tenant id.

    One tenant using up its limits never changes another tenant's limits.
    State is in memory, so it resets on restart. A real deployment would use Redis.
    """

    def __init__(self, requests_per_minute=20, daily_token_budget=200_000, clock=time.time):
        self.requests_per_minute = requests_per_minute
        self.daily_token_budget = daily_token_budget
        self.clock = clock
        self._request_times = defaultdict(deque)
        self._tokens_today = defaultdict(int)
        self._token_day = {}

    def check(self, tenant_id):
        """Call before running the agent. Raises LimitError if the tenant is over a limit."""
        now = self.clock()

        # Rate limit: keep only requests from the last 60 seconds
        recent = self._request_times[tenant_id]
        while recent and now - recent[0] >= 60:
            recent.popleft()
        if len(recent) >= self.requests_per_minute:
            raise LimitError("rate limit exceeded")

        # Budget: tokens already used today
        if self._used_today(tenant_id, now) >= self.daily_token_budget:
            raise LimitError("daily token budget used up")

        recent.append(now)

    def record_tokens(self, tenant_id, tokens):
        """Call after the agent finishes, with the tokens it used."""
        now = self.clock()
        self._used_today(tenant_id, now)  # resets the counter if the day changed
        self._tokens_today[tenant_id] += tokens

    def _used_today(self, tenant_id, now):
        today = int(now // 86400)
        if self._token_day.get(tenant_id) != today:
            self._token_day[tenant_id] = today
            self._tokens_today[tenant_id] = 0
        return self._tokens_today[tenant_id]