"""A frozen high water mark and stable sys_id pagination inside each UTC window."""

from datetime import UTC, datetime, timedelta

from pydantic import AwareDatetime, BaseModel

from service.errors import Problem
from service.servicenow.models import SysId
from service.servicenow.transport import Client


class Signal(BaseModel):
    id: SysId
    changed: AwareDatetime


class Clock(BaseModel):
    now: AwareDatetime
    signal: Signal | None


class Progress(BaseModel):
    full: AwareDatetime | None = None
    watermark: AwareDatetime | None = None
    lower: AwareDatetime | None = None
    upper: AwareDatetime | None = None
    due: AwareDatetime | None = None
    last: Signal | None = None

    def begin(self, client: Client, now: datetime) -> bool:
        if self.upper:
            return True
        clock = Clock.model_validate(client.call("window", events=client.policy.events))
        if (
            abs(clock.now - now) > timedelta(minutes=2)
            or self.watermark
            and clock.now < self.watermark
        ):
            raise Problem("sn_clock", 502)
        event = clock.signal
        if event and (
            not client.policy.events
            or event.changed > clock.now
            or clock.now - event.changed > timedelta(minutes=10)
        ):
            raise Problem("sn_protocol", 502)
        changed = bool(
            event
            and (
                not self.last
                or (event.changed, event.id) > (self.last.changed, self.last.id)
                and event.id != self.last.id
            )
        )
        if not changed and self.due and self.due > now:
            return False
        if changed:
            self.last = event
        # A change hint is deliberately opaque. Reconcile all files and
        # withdrawals, including changes with an unchanged parent timestamp.
        if (
            client.policy.incremental
            and self.full
            and self.watermark
            and not changed
            and clock.now - self.full < timedelta(hours=6)
        ):
            self.lower = self.watermark - timedelta(minutes=2)
        self.upper = clock.now
        return True

    def finish(self, now: datetime, interval: int) -> None:
        assert self.upper
        if not self.lower:
            self.full = self.upper
        self.watermark = self.upper
        self.due = now + timedelta(minutes=interval)
        if not self.lower and now - self.upper > timedelta(minutes=2):
            self.due = now
        self.upper = self.lower = None

    def delay(self, now: datetime, events: bool) -> int:
        assert self.due
        seconds = max(1, int((self.due - now).total_seconds()))
        return min(60, seconds) if events else seconds


def stamp(value: datetime | None) -> str | None:
    return value.astimezone(UTC).strftime("%Y-%m-%d %H:%M:%S") if value else None
