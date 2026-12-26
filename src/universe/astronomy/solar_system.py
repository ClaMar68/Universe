from datetime import datetime, timezone
from typing import Protocol

from universe.astronomy.physical import PHYSICAL_BODIES
from universe.astronomy.satellites import SATELLITES, SATELLITE_ORBITS
from universe.astronomy.pluto import PLUTO_ORBIT_SOURCE, pluto_heliocentric_state
from universe.core.celestial_object import (
    CelestialObject,
    DataQuality,
    ObjectKind,
    Provenance,
    ReferenceFrame,
    StateVector,
)
from universe.core.relations import ObjectRelation, RelationKind, UniverseModel

SOLAR_SYSTEM_FRAME = ReferenceFrame(
    "icrs:solar-system-barycentric", "sol:ssb", "ICRS"
)
ASTROPY_SOURCE = Provenance(
    "Astropy builtin ephemeris (ERFA; approximate)",
    DataQuality.INFERRED,
    "https://docs.astropy.org/en/stable/api/astropy.coordinates.get_body_barycentric_posvel.html",
)
RELATION_SOURCE = Provenance(
    "Solar system body association",
    DataQuality.MEASURED,
    "https://science.nasa.gov/solar-system/",
)
BODY_DEFINITIONS = (
    ("sun", "Sun", ObjectKind.STAR, None),
    ("mercury", "Mercury", ObjectKind.PLANET, "sun"),
    ("venus", "Venus", ObjectKind.PLANET, "sun"),
    ("earth", "Earth", ObjectKind.PLANET, "sun"),
    ("moon", "Moon", ObjectKind.MOON, "earth"),
    ("mars", "Mars", ObjectKind.PLANET, "sun"),
    ("jupiter", "Jupiter", ObjectKind.PLANET, "sun"),
    ("saturn", "Saturn", ObjectKind.PLANET, "sun"),
    ("uranus", "Uranus", ObjectKind.PLANET, "sun"),
    ("neptune", "Neptune", ObjectKind.PLANET, "sun"),
    ("pluto", "Pluto", ObjectKind.DWARF_PLANET, "sun"),
    ("earth-moon-barycenter", "Earth-Moon barycenter", ObjectKind.BARYCENTER, None),
    *((name, name.title(), ObjectKind.MOON, moon.parent) for name, moon in SATELLITES.items()),
)


def solar_id(body: str) -> str:
    return f"sol:{body}"


class StateProvider(Protocol):
    def states_at(
        self, epoch_utc: datetime, bodies: tuple[str, ...]
    ) -> dict[str, StateVector]: ...


class AstropyEphemeris:
    def states_at(
        self, epoch_utc: datetime, bodies: tuple[str, ...]
    ) -> dict[str, StateVector]:
        from astropy import units as u
        from astropy.coordinates import get_body_barycentric_posvel
        from astropy.time import Time
        from astropy.utils import iers

        if epoch_utc.utcoffset() is None:
            raise ValueError("An aware UTC epoch is required")
        epoch_utc = epoch_utc.astimezone(timezone.utc)
        result = {}

        with iers.conf.set_temp("auto_download", False):
            time = Time(epoch_utc, scale="utc").tdb
            required = tuple(dict.fromkeys((*bodies, *(SATELLITES[key].parent for key in bodies if key in SATELLITES))))
            for body in required:
                if body == "pluto" or body in SATELLITES:
                    continue
                position, velocity = get_body_barycentric_posvel(
                    body, time, ephemeris="builtin"
                )
                result[body] = StateVector(
                    position_m=tuple(position.xyz.to_value(u.m)),
                    velocity_m_s=tuple(velocity.xyz.to_value(u.m / u.s)),
                    frame=SOLAR_SYSTEM_FRAME,
                    epoch_utc=epoch_utc,
                    provenance=ASTROPY_SOURCE,
                )

            tdb_days = (float(time.jd1) - 2451545.0) + float(time.jd2)
            if "pluto" in required:
                sun = result.get("sun")
                if sun is None:
                    sun_position, sun_velocity = get_body_barycentric_posvel(
                        "sun", time, ephemeris="builtin"
                    )
                    origin = tuple(sun_position.xyz.to_value(u.m))
                    origin_velocity = tuple(sun_velocity.xyz.to_value(u.m / u.s))
                else:
                    origin = sun.position_m
                    origin_velocity = sun.velocity_m_s
                position, velocity = pluto_heliocentric_state(tdb_days)
                result["pluto"] = StateVector(
                    position_m=tuple(a + b for a, b in zip(origin, position, strict=True)),
                    velocity_m_s=tuple(a + b for a, b in zip(origin_velocity, velocity, strict=True)),
                    frame=SOLAR_SYSTEM_FRAME,
                    epoch_utc=epoch_utc,
                    provenance=PLUTO_ORBIT_SOURCE,
                )

            for key in bodies:
                if key not in SATELLITES:
                    continue
                satellite = SATELLITES[key]
                parent = result[satellite.parent]
                position, velocity = satellite.state_m(tdb_days)
                result[key] = StateVector(
                    position_m=tuple(a+b for a,b in zip(parent.position_m, position, strict=True)),
                    velocity_m_s=tuple(a+b for a,b in zip(parent.velocity_m_s, velocity, strict=True)),
                    frame=SOLAR_SYSTEM_FRAME, epoch_utc=epoch_utc, provenance=SATELLITE_ORBITS,
                )

        return {key: result[key] for key in bodies}


class SolarSystem:
    def __init__(self, provider: StateProvider | None = None) -> None:
        self._provider = provider if provider is not None else AstropyEphemeris()

    def snapshot(self, epoch_utc: datetime) -> UniverseModel:
        if epoch_utc.utcoffset() is None:
            raise ValueError("An aware UTC epoch is required")
        epoch_utc = epoch_utc.astimezone(timezone.utc)
        keys = tuple(body[0] for body in BODY_DEFINITIONS)
        states = self._provider.states_at(epoch_utc, keys)
        if set(states) != set(keys):
            raise ValueError("Ephemeris returned an incomplete or unexpected body set")

        model = UniverseModel()
        for key, name, kind, _ in BODY_DEFINITIONS:
            state = states[key]
            if state.frame != SOLAR_SYSTEM_FRAME or state.epoch_utc != epoch_utc:
                raise ValueError(f"Inconsistent state frame or epoch: {key}")
            physical = PHYSICAL_BODIES.get(key)
            model.add_object(
                CelestialObject(
                    object_id=solar_id(key),
                    name=name,
                    kind=kind,
                    provenance=RELATION_SOURCE,
                    state=state,
                    radius_m=physical.radius_m if physical else None,
                    mass_kg=physical.mass_kg if physical else None,
                )
            )

        for key, _, _, parent in BODY_DEFINITIONS:
            if parent is not None:
                model.add_relation(
                    ObjectRelation(
                        solar_id(key),
                        solar_id(parent),
                        RelationKind.ORBITS,
                        RELATION_SOURCE,
                    )
                )

        for key in ("earth", "moon"):
            model.add_relation(
                ObjectRelation(
                    solar_id(key),
                    solar_id("earth-moon-barycenter"),
                    RelationKind.BOUND_TO,
                    RELATION_SOURCE,
                )
            )

        return model
