"""Limits that keep the public question box safe and affordable.

They live in memory, which is right for one Render instance: a restart forgets them, but
the prepaid Claude credit still stands behind them.
"""

import hashlib
import threading
import time
from collections import defaultdict, deque
from collections.abc import Callable
from datetime import UTC, date, datetime

Clock = Callable[[], float]  # seconds since 1970, like time.time

HOUR = 3600


def _day(seconds: float) -> date:
    return datetime.fromtimestamp(seconds, UTC).date()


def visitor_key(forwarded_for: str | None, client_host: str | None) -> str:
    """A short, one-way label for a visitor, so raw IP addresses are never kept.

    Render puts the visitor's address first in X-Forwarded-For.
    """
    address = (forwarded_for or "").split(",")[0].strip() or client_host or "unknown"
    return hashlib.sha256(address.encode()).hexdigest()[:16]


def question_cost(
    input_tokens: int, output_tokens: int, input_per_mtok: float, output_per_mtok: float
) -> float:
    """What one question cost in US dollars."""
    return (input_tokens * input_per_mtok + output_tokens * output_per_mtok) / 1_000_000


class RateLimiter:
    """At most per_visitor_per_hour questions from one visitor in any hour, and per_day
    questions from everyone together in a calendar day (UTC)."""

    def __init__(self, per_visitor_per_hour: int, per_day: int, clock: Clock = time.time) -> None:
        self.per_visitor_per_hour = per_visitor_per_hour
        self.per_day = per_day
        self.clock = clock
        self._recent: defaultdict[str, deque[float]] = defaultdict(deque)
        self._day = _day(clock())
        self._today = 0
        self._lock = threading.Lock()  # FastAPI answers requests on several threads

    def check(self, visitor: str) -> str | None:
        """Count this question if it's allowed. Returns why not, or None if it's fine."""
        with self._lock:
            now = self.clock()
            if _day(now) != self._day:
                self._day, self._today = _day(now), 0
            recent = self._recent[visitor]
            while recent and recent[0] <= now - HOUR:
                recent.popleft()
            if self._today >= self.per_day:
                return "The demo has answered all the questions it can today. Please try tomorrow."
            if len(recent) >= self.per_visitor_per_hour:
                return "You've asked a lot of questions this hour. Please try again a bit later."
            recent.append(now)
            self._today += 1
            return None


class DailyBudget:
    """Stops new questions once today's Claude spend reaches limit_usd."""

    def __init__(self, limit_usd: float, clock: Clock = time.time) -> None:
        self.limit_usd = limit_usd
        self.clock = clock
        self._day = _day(clock())
        self._spent = 0.0
        self._lock = threading.Lock()

    def _roll(self) -> None:
        today = _day(self.clock())
        if today != self._day:
            self._day, self._spent = today, 0.0

    def allows(self) -> bool:
        with self._lock:
            self._roll()
            return self._spent < self.limit_usd

    def add(self, usd: float) -> None:
        with self._lock:
            self._roll()
            self._spent += usd

    def spent_today(self) -> float:
        with self._lock:
            self._roll()
            return self._spent


class DailyAllowance:
    """At most per_visitor_per_day uses from one visitor in a calendar day (UTC), and,
    if total_per_day is set, at most that many from everyone together."""

    def __init__(
        self,
        per_visitor_per_day: int,
        noun: str,
        total_per_day: int | None = None,
        clock: Clock = time.time,
    ) -> None:
        self.per_visitor_per_day = per_visitor_per_day
        self.noun = noun  # "questions" or "dashboards", for the messages
        self.total_per_day = total_per_day
        self.clock = clock
        self._day = _day(clock())
        self._counts: defaultdict[str, int] = defaultdict(int)
        self._total = 0
        self._lock = threading.Lock()

    def check(self, visitor: str) -> str | None:
        """Count this use if it's allowed. Returns why not, or None if it's fine."""
        with self._lock:
            today = _day(self.clock())
            if today != self._day:
                self._day, self._total = today, 0
                self._counts.clear()
            if self.total_per_day is not None and self._total >= self.total_per_day:
                return f"The demo has answered all the {self.noun} it can today."
            if self._counts[visitor] >= self.per_visitor_per_day:
                return f"You've reached today's limit of {self.per_visitor_per_day} {self.noun}."
            self._counts[visitor] += 1
            self._total += 1
            return None
