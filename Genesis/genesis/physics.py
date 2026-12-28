from dataclasses import dataclass
from hashlib import sha256
from pathlib import Path
import json
import math

CODATA_G = 6.67430e-11
STANDARD_G = 9.80665

Vector = tuple[float, float, float]


def scalar(value, name, minimum=None, strict=False):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{name} must be a number")
    try:
        value = float(value)
    except OverflowError as error:
        raise ValueError(f"{name} must be finite") from error
    if not math.isfinite(value):
        raise ValueError(f"{name} must be finite")
    if minimum is not None and (value < minimum or (strict and value == minimum)):
        raise ValueError(f"{name} must be {'>' if strict else '>='} {minimum}")
    return value


def vec(value):
    if len(value) != 3:
        raise ValueError("A vector must have three components")
    return tuple(scalar(x, "vector component") for x in value)


def add(a: Vector, b: Vector) -> Vector:
    return tuple(x+y for x, y in zip(vec(a), vec(b)))


def sub(a: Vector, b: Vector) -> Vector:
    return tuple(x-y for x, y in zip(vec(a), vec(b)))


def scale(v: Vector, factor: float) -> Vector:
    factor = scalar(factor, "factor")
    return tuple(x*factor for x in vec(v))


def dot(a: Vector, b: Vector) -> float:
    return math.fsum(x*y for x, y in zip(vec(a), vec(b)))


def norm(v: Vector) -> float:
    return math.hypot(*vec(v))


def positive(value, name):
    return scalar(value, name, 0, strict=True)


def validate_keys(obj, required, optional=()):
    if not isinstance(obj, dict):
        raise ValueError("Configuration section must be an object")
    missing = set(required) - obj.keys()
    extra = obj.keys() - set(required) - set(optional)
    if missing or extra:
        raise ValueError(f"Configuration keys: missing={sorted(missing)}, unknown={sorted(extra)}")


@dataclass(frozen=True)
class NewtonianGravity:
    constant: float = CODATA_G

    def __post_init__(self):
        positive(self.constant, "G")

    def attraction(self, mass1: float, mass2: float, displacement: Vector) -> Vector:
        m1, m2 = positive(mass1, "mass1"), positive(mass2, "mass2")
        r = positive(norm(displacement), "separation")
        return scale(displacement, self.constant*m1*m2/r**3)

    def acceleration(self, source_mass: float, displacement: Vector) -> Vector:
        mass = positive(source_mass, "source mass")
        r = positive(norm(displacement), "separation")
        return scale(displacement, self.constant*mass/r**3)

    def potential(self, mass1: float, mass2: float, distance: float) -> float:
        return -self.constant*positive(mass1, "mass1")*positive(mass2, "mass2")/positive(distance, "separation")

    def surface_acceleration(self, mass: float, radius: float) -> float:
        return self.constant*positive(mass, "planet mass")/positive(radius, "radius")**2

    def mass_for_surface_acceleration(self, gravity: float, radius: float) -> float:
        return positive(gravity, "surface gravity")*positive(radius, "radius")**2/self.constant


GRAVITY_MODELS = {"newtonian": NewtonianGravity}


@dataclass(frozen=True)
class Planet:
    radius_m: float
    mass_kg: float

    def __post_init__(self):
        positive(self.radius_m, "planet radius")
        positive(self.mass_kg, "planet mass")


@dataclass(frozen=True)
class PhysicsProfile:
    name: str
    gravity_law: str
    gravity: NewtonianGravity
    planet: Planet
    fingerprint: str

    @classmethod
    def from_dict(cls, data):
        validate_keys(data, ("schema_version", "name", "gravity_law", "constants", "planet"))
        if type(data["schema_version"]) is not int or data["schema_version"] != 1:
            raise ValueError("Unsupported profile schema")
        if not isinstance(data["name"], str) or not data["name"].strip():
            raise ValueError("Profile must have a name")
        model = data["gravity_law"]
        if not isinstance(model, str) or model not in GRAVITY_MODELS:
            raise ValueError("Unknown gravity law")
        constants = data["constants"]
        validate_keys(constants, ("gravitational_constant_m3_kg_s2",))
        gravity = GRAVITY_MODELS[model](positive(constants["gravitational_constant_m3_kg_s2"], "G"))
        settings = data["planet"]
        validate_keys(settings, ("radius_m",), ("mass_kg", "surface_gravity_m_s2"))
        radius = positive(settings["radius_m"], "planet radius")
        if ("mass_kg" in settings) == ("surface_gravity_m_s2" in settings):
            raise ValueError("Specify exactly one of mass_kg and surface_gravity_m_s2")
        if "mass_kg" in settings:
            mass = positive(settings["mass_kg"], "planet mass")
        else:
            mass = gravity.mass_for_surface_acceleration(settings["surface_gravity_m_s2"], radius)
        planet = Planet(radius, mass)
        fingerprint = sha256(json.dumps(data, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()).hexdigest()
        return cls(data["name"], model, gravity, planet, fingerprint)

    @classmethod
    def load(cls, path):
        return cls.from_dict(json.loads(Path(path).read_text(encoding="utf-8")))

    @property
    def modified_constant(self):
        return self.gravity.constant != CODATA_G

    @property
    def surface_gravity(self):
        return self.gravity.surface_acceleration(self.planet.mass_kg, self.planet.radius_m)

    def local_gravity(self) -> Vector:
        return (0., 0., -self.surface_gravity)

    def planetary_gravity(self, position_from_center: Vector) -> Vector:
        if norm(position_from_center) < self.planet.radius_m:
            raise ValueError("Interior gravity is not yet modeled")
        return self.gravity.acceleration(self.planet.mass_kg, scale(position_from_center, -1.))

    def local_potential_energy(self, mass_kg, height_m):
        return positive(mass_kg, "mass")*self.surface_gravity*scalar(height_m, "height")


@dataclass(frozen=True)
class BodyState:
    position_m: Vector
    velocity_m_s: Vector
    mass_kg: float

    def __post_init__(self):
        object.__setattr__(self, "position_m", vec(self.position_m))
        object.__setattr__(self, "velocity_m_s", vec(self.velocity_m_s))
        object.__setattr__(self, "mass_kg", positive(self.mass_kg, "mass"))

    @property
    def momentum(self):
        return scale(self.velocity_m_s, self.mass_kg)

    @property
    def kinetic_energy(self):
        return .5*self.mass_kg*dot(self.velocity_m_s, self.velocity_m_s)


def force_acceleration(mass_kg, force_n: Vector) -> Vector:
    return scale(force_n, 1./positive(mass_kg, "mass"))


def advance(state: BodyState, dt_s: float, acceleration_at) -> BodyState:
    dt = positive(dt_s, "time step")
    a0 = vec(acceleration_at(state.position_m))
    position = add(add(state.position_m, scale(state.velocity_m_s, dt)), scale(a0, .5*dt**2))
    a1 = vec(acceleration_at(position))
    velocity = add(state.velocity_m_s, scale(add(a0, a1), .5*dt))
    return BodyState(position, velocity, state.mass_kg)


@dataclass(frozen=True)
class CollisionResult:
    velocity1_m_s: Vector
    velocity2_m_s: Vector
    dissipated_energy_j: float


def collision(mass1_kg, mass2_kg, velocity1: Vector, velocity2: Vector,
              normal_1_to_2: Vector, restitution=1.) -> CollisionResult:
    m1, m2 = positive(mass1_kg, "mass1"), positive(mass2_kg, "mass2")
    v1, v2 = vec(velocity1), vec(velocity2)
    e = scalar(restitution, "restitution", 0)
    if e > 1:
        raise ValueError("Passive restitution cannot exceed one")
    n = scale(normal_1_to_2, 1./positive(norm(normal_1_to_2), "contact normal"))
    closing = dot(sub(v1, v2), n)
    if closing <= 0:
        return CollisionResult(v1, v2, 0.)
    impulse = (1.+e)*closing/(1./m1 + 1./m2)
    out1 = sub(v1, scale(n, impulse/m1))
    out2 = add(v2, scale(n, impulse/m2))
    dissipated = .5*(1.-e**2)*closing**2/(1./m1+1./m2)
    return CollisionResult(out1, out2, dissipated)


def fall_from_rest(height_m, gravity_m_s2):
    h = scalar(height_m, "height", 0)
    g = positive(gravity_m_s2, "gravity")
    return math.sqrt(2*h/g), math.sqrt(2*g*h)
