from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from time import monotonic_ns, time_ns
from typing import Callable

NANOSECONDS_PER_SECOND = 1_000_000_000


def utc_from_unix_ns(unix_ns: int) -> datetime:
    seconds, nanoseconds = divmod(unix_ns, NANOSECONDS_PER_SECOND)
    return datetime.fromtimestamp(seconds, tz=timezone.utc) + timedelta(
        microseconds=nanoseconds // 1000
    )


@dataclass(frozen=True, slots=True)
class ClockSnapshot:
    utc: datetime
    unix_ns: int
    elapsed_seconds: float
    session_elapsed_seconds: float
    wall_clock_adjustment_seconds: float

    def astronomical_time(self):
        from astropy.time import Time

        return Time(self.utc, scale="utc")


class UniverseClock:
    def __init__(
        self,
        *,
        wall_clock_ns: Callable[[], int] = time_ns,
        monotonic_clock_ns: Callable[[], int] = monotonic_ns,
    ) -> None:
        self._wall_clock_ns = wall_clock_ns
        self._monotonic_clock_ns = monotonic_clock_ns
        self._started_monotonic_ns = self._monotonic_clock_ns()
        self._last_monotonic_ns = self._started_monotonic_ns
        self._last_wall_ns = self._wall_clock_ns()

    def sample(self) -> ClockSnapshot:
        monotonic_now = self._monotonic_clock_ns()
        wall_now = self._wall_clock_ns()

        if monotonic_now < self._last_monotonic_ns:
            raise RuntimeError("Monotonic clock moved backwards")

        elapsed_ns = monotonic_now - self._last_monotonic_ns
        wall_elapsed_ns = wall_now - self._last_wall_ns

        result = ClockSnapshot(
            utc=utc_from_unix_ns(wall_now),
            unix_ns=wall_now,
            elapsed_seconds=elapsed_ns / NANOSECONDS_PER_SECOND,
            session_elapsed_seconds=(
                monotonic_now - self._started_monotonic_ns
            ) / NANOSECONDS_PER_SECOND,
            wall_clock_adjustment_seconds=(
                wall_elapsed_ns - elapsed_ns
            ) / NANOSECONDS_PER_SECOND,
        )

        self._last_monotonic_ns = monotonic_now
        self._last_wall_ns = wall_now
        return result
