from dataclasses import dataclass
from enum import StrEnum

from universe.core.celestial_object import CelestialObject, Provenance


class RelationKind(StrEnum):
    MEMBER_OF = "member_of"
    ORBITS = "orbits"
    BOUND_TO = "bound_to"


@dataclass(frozen=True, slots=True)
class ObjectRelation:
    subject_id: str
    target_id: str
    kind: RelationKind
    provenance: Provenance

    def __post_init__(self) -> None:
        if not self.subject_id.strip() or not self.target_id.strip():
            raise ValueError("Relation endpoints must be identified")
        if self.subject_id == self.target_id:
            raise ValueError("An object cannot relate to itself")


class UniverseModel:
    def __init__(self) -> None:
        self._objects: dict[str, CelestialObject] = {}
        self._relations: dict[tuple[str, RelationKind, str], ObjectRelation] = {}

    def add_object(self, obj: CelestialObject) -> None:
        if obj.object_id in self._objects:
            raise ValueError(f"Object ID already exists: {obj.object_id}")
        self._objects[obj.object_id] = obj

    @property
    def objects(self) -> tuple[CelestialObject, ...]:
        return tuple(self._objects.values())

    def get_object(self, object_id: str) -> CelestialObject:
        return self._objects[object_id]

    def add_relation(self, relation: ObjectRelation) -> None:
        for endpoint in (relation.subject_id, relation.target_id):
            if endpoint not in self._objects:
                raise KeyError(f"Unknown object ID: {endpoint}")

        subject, target = relation.subject_id, relation.target_id

        if relation.kind == RelationKind.BOUND_TO:
            subject, target = sorted((subject, target))

        key = (subject, relation.kind, target)

        if key in self._relations:
            raise ValueError("Relation already exists")

        self._relations[key] = relation

    def relations_for(self, object_id: str) -> tuple[ObjectRelation, ...]:
        self.get_object(object_id)
        return tuple(
            relation
            for relation in self._relations.values()
            if object_id in (relation.subject_id, relation.target_id)
        )
