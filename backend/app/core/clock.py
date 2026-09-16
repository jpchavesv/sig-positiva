from __future__ import annotations

from datetime import UTC, date, datetime
from typing import Protocol
from zoneinfo import ZoneInfo


class Clock(Protocol):
    def now(self) -> datetime: ...

    def today(self, timezone: str = "America/Bogota") -> date: ...


class SystemClock:
    def now(self) -> datetime:
        return datetime.now(UTC)

    def today(self, timezone: str = "America/Bogota") -> date:
        return self.now().astimezone(ZoneInfo(timezone)).date()


clock: Clock = SystemClock()
