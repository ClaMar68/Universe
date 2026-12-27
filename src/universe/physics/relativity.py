from dataclasses import dataclass
from math import hypot, isfinite, sqrt

from universe.navigation.travel import LIGHT_SPEED_M_S as C


def proper_time_rate(speed_m_s):
    beta = speed_m_s / C
    if not isfinite(beta) or not 0 <= beta < 1:
        return None
    return sqrt((1-beta)*(1+beta))


def doppler_ratio(observer_velocity, emitter_velocity, toward_emitter):
    if emitter_velocity is None:
        return None
    observer_rate = proper_time_rate(hypot(*observer_velocity))
    emitter_rate = proper_time_rate(hypot(*emitter_velocity))
    distance = hypot(*toward_emitter)
    if observer_rate is None or emitter_rate is None or not isfinite(distance) or distance <= 0:
        return None
    direction = tuple(x/distance for x in toward_emitter)
    observer = 1 + sum(v*n/C for v,n in zip(observer_velocity,direction,strict=True))
    emitter = 1 + sum(v*n/C for v,n in zip(emitter_velocity,direction,strict=True))
    return observer * emitter_rate / (emitter * observer_rate)


@dataclass
class SublightClock:
    proper_seconds: float = 0.
    excluded_seconds: float = 0.
    rate: float | None = 1.

    def advance(self, elapsed, velocity, *, fictional_segment=False):
        if not isfinite(elapsed) or elapsed < 0:
            raise ValueError("Elapsed time must be finite and nonnegative")
        self.rate = None if fictional_segment else proper_time_rate(hypot(*velocity))
        if self.rate is None:
            self.excluded_seconds += elapsed
        else:
            self.proper_seconds += elapsed*self.rate
