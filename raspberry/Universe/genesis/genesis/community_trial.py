from collections import Counter
from dataclasses import dataclass, field, replace

from .discovery import DISCOVERY_ACTIONS
from .experiment import DROP, TAKE, THROW, LOOSE_FOOD
from .fauna import clear_line
from .fear_trial import FearHabitat, FearLearner, FearPerception, distance, flight_threshold, CAUTION_THRESHOLD
from .learning import HEARING_RANGE, TURN_LEFT, TURN_RIGHT
from .planning import PlanningLearner, Session, neighbor, Goal

COMMUNITY_ACTIONS = DISCOVERY_ACTIONS + ("gather", "alarm_call")
GATHER, ALARM = range(len(DISCOVERY_ACTIONS), len(COMMUNITY_ACTIONS))


@dataclass
class PlaceEvidence:
    attacks: float = 0.
    safe_exposures: int = 0
    animal_escape: int = 0
    recovered: int = 0
    deposited: int = 0

    @property
    def safety(self):
        return min(1., (self.safe_exposures + 2*self.animal_escape)/12.)/(1.+self.attacks)

    @property
    def risk(self):
        return self.attacks/(1.+.15*self.safe_exposures)


@dataclass
class CommunityMemory:
    places: dict = field(default_factory=dict)
    piles: dict = field(default_factory=dict)
    counters: Counter = field(default_factory=Counter)
    carrying_from: tuple | None = None
    loose_eaten: int = 0
    alarm_until: int = -1
    alarm_direction: int = 4

    def place(self, cell):
        return self.places.setdefault(cell, PlaceEvidence())


@dataclass(frozen=True)
class CommunityPerception(FearPerception):
    places: tuple
    piles: tuple
    carrying_food: int
    carrying_loose: bool
    carrying_from: tuple | None
    loose_eaten: int
    alarm_direction: int
    health: float


class CommunityHabitat(FearHabitat):
    action_names = COMMUNITY_ACTIONS

    def __init__(self, seed, **kwargs):
        super().__init__(seed, **kwargs)
        self.community = [CommunityMemory(), CommunityMemory()]
        self.loose_carry = [self.add(LOOSE_FOOD, b.position, .25, .1, portions=0) for b in self.bodies]
        self.peak_shelter_stock = self.shelter_stock()
        self.alarm_last = [-100, -100]

    @staticmethod
    def depleted(obj):
        return (obj.kind == LOOSE_FOOD and obj.portions == 0) or FearHabitat.depleted(obj)

    def stock_at(self, cell):
        return self.food.get(cell, 0) + sum(o.portions for o in self.objects.values()
            if o.cell == cell and o.holder is None and o.parent is None and o.height == 0.)

    def shelter_stock(self):
        return sum(self.stock_at(cell) for cell in self.shelter)

    def learn_threat(self, index, species, position, direct):
        super().learn_threat(index, species, position, direct)
        self.community[index].place(position).attacks += 2. if direct else 1.

    def observe(self, index):
        state = super().observe(index)
        b = self.bodies[index]
        if b.alive and not b.sleeping:
            memory = self.community[index]
            for cell, _ in self.visible_cells(b.position, b.heading)[0]:
                memory.piles[cell] = (self.food.get(cell, 0), self.ticks)
        return state

    def planning_perception(self, index, state):
        view = super().planning_perception(index, state)
        memory = self.community[index]
        b = self.bodies[index]
        held = self.held(index)
        known_places = tuple(sorted((cell, p.safety, p.risk, p.recovered, p.deposited)
                                     for cell, p in memory.places.items()))
        dangers = dict(view.dangers)
        for cell, p in memory.places.items():
            dangers[cell] = max(dangers.get(cell, 0), 2.*p.risk)
        weight = 1.-.7*max(0., (max(view.needs)-.75)/.25)
        return CommunityPerception(**(vars(view) | {"dangers": tuple(sorted(
            (cell, risk*weight) for cell, risk in dangers.items()))}),
            places=known_places, piles=tuple(sorted((cell, count, tick)
                for cell, (count, tick) in memory.piles.items())),
            carrying_food=held.portions if held else 0,
            carrying_loose=bool(held and held.kind == LOOSE_FOOD),
            carrying_from=memory.carrying_from, loose_eaten=memory.loose_eaten,
            alarm_direction=memory.alarm_direction if self.ticks <= memory.alarm_until else 4,
            health=b.health)

    def consume_food(self, index):
        b = self.bodies[index]
        loose = self.food.get(b.position, 0)
        result = super().consume_food(index)
        if result and self.food.get(b.position, 0) < loose:
            self.community[index].loose_eaten += 1
        return result

    def _release(self, index, action, obj, cell, energy=0.):
        memory = self.community[index]
        origin, portions = memory.carrying_from, obj.portions
        super()._release(index, action, obj, cell, energy)
        if obj.kind == LOOSE_FOOD and portions:
            self.food[cell] = self.food.get(cell, 0)+portions
            obj.portions = 0
        if portions and origin is not None and cell != origin:
            memory.counters["food_portions_relocated"] += portions
            if action == DROP:
                memory.counters["food_portions_deposited"] += portions
                memory.place(cell).deposited += portions
                if cell in self.shelter:
                    memory.counters["food_portions_deposited_in_shelter"] += portions
                self._effect(index, action, "food_deposited", obj)
                self.events[-1]["cell"] = list(cell)
                self.events[-1]["portions"] = portions
        memory.carrying_from = None

    def apply_object_action(self, index, action):
        b, memory = self.bodies[index], self.community[index]
        if action == GATHER:
            memory.counters["gather_attempts"] += 1
            if self.hands[index] is None and not self.elevation[index] and self.food.get(b.position, 0):
                self.food[b.position] -= 1
                obj = self.loose_carry[index]
                obj.cell, obj.height, obj.holder, obj.portions = b.position, 1., index, 1
                self.hands[index] = obj.id
                memory.carrying_from = b.position
                memory.counters["loose_portions_collected"] += 1
                self._effect(index, action, "food_collected", obj)
            return
        if action == ALARM:
            memory.counters["alarm_attempts"] += 1
            if self.fear_memory[index].level >= CAUTION_THRESHOLD and self.ticks-self.alarm_last[index] >= 12:
                b.signaling = True
                self.alarm_last[index] = self.ticks
                memory.counters["alarm_calls"] += 1
                self._effect(index, action, "alarm_call")
            return
        before = self.held(index)
        super().apply_object_action(index, action)
        after = self.held(index)
        if action == TAKE and before is None and after is not None and after.portions:
            memory.carrying_from = b.position
            memory.counters["object_food_portions_collected"] += after.portions

    def step(self, actions):
        before = [(b.position, b.energy, b.alive, b.sleeping) for b in self.bodies]
        attacks = [c["lion_attacks"] for c in self.fauna_contacts]
        old_cat = self.cat.position
        old_lion = self.lion.position
        old_cat_seen = [not b.sleeping and b.alive and old_cat in dict(self.visible_cells(b.position, b.heading)[0])
                        for b in self.bodies]
        old_lion_seen = [not b.sleeping and b.alive and old_lion in dict(self.visible_cells(b.position, b.heading)[0])
                         for b in self.bodies]
        result = super().step(actions)
        for i, b in enumerate(self.bodies):
            m = self.community[i]
            pos, energy, alive, sleeping = before[i]
            obj = self.loose_carry[i]
            if obj.portions and obj.holder is None:
                self.food[obj.cell] = self.food.get(obj.cell, 0)+obj.portions
                obj.portions = 0
            held = self.held(i)
            if held is None or not held.portions:
                m.carrying_from = None
            if not (alive and b.alive and not sleeping and not b.sleeping):
                continue
            if b.position == pos and b.energy > energy + .005:
                m.place(pos).recovered += 1
            fm = self.fear_memory[i]
            if (fm.threat_cell is not None and fm.source in ("sight", "sound")
                    and fm.level >= CAUTION_THRESHOLD and 1. <= distance(b.position, fm.threat_cell) <= 3.
                    and self.fauna_contacts[i]["lion_attacks"] == attacks[i]):
                m.place(b.position).safe_exposures += 1
            visible = dict(self.visible_cells(b.position, b.heading)[0])
            if (old_cat_seen[i] and old_lion_seen[i] and self.cat.alive and self.lion.alive
                    and old_cat != self.cat.position and self.cat.position in visible
                    and distance(old_cat, old_lion) <= 3.
                    and distance(self.cat.position, old_lion) > distance(old_cat, old_lion)):
                m.place(self.cat.position).animal_escape += 1
                m.counters["observed_cat_escape_steps"] += 1
            sender = 1-i
            peer = self.bodies[sender]
            if (self.alarm_last[sender] == self.ticks-1 and peer.alive
                    and distance(b.position, peer.position) <= HEARING_RANGE):
                m.alarm_until = self.ticks+3
                m.alarm_direction = self.bearing(b.position, peer.position)
                m.counters["alarms_heard"] += 1
                self.event("alarm_heard", i, sender)
                self.events[-1]["tick"] = self.ticks
                if self.lion.alive and self.lion.position in visible:
                    prior = fm.associations.get("lion", 0.)
                    fm.associations["lion"] = max(prior, .35)
                    fm.level = max(fm.level, .35)
                    fm.threat_cell, fm.threat_species = self.lion.position, "lion"
                    fm.source, fm.perceived_tick = "alarm_and_sight", self.ticks
                    m.counters["alarm_with_visible_lion"] += 1
                    if fm.first_learned_tick is None:
                        fm.first_learned_tick = self.ticks
        self.peak_shelter_stock = max(self.peak_shelter_stock, self.shelter_stock())
        return result

    def community_stats(self, index):
        m = self.community[index]
        return {"counters": dict(m.counters), "loose_food_eaten": m.loose_eaten,
                "carrying_from": list(m.carrying_from) if m.carrying_from is not None else None, "places": [
                    {"cell": list(cell), **vars(p), "safety_estimate": p.safety, "risk_estimate": p.risk}
                    for cell, p in sorted(m.places.items())],
                "remembered_loose_piles": [{"cell": list(cell), "portions": count, "last_seen_tick": tick}
                    for cell, (count, tick) in sorted(m.piles.items())]}

    def experiment_stats(self, index):
        return super().experiment_stats(index) | {"community": self.community_stats(index)}

    def contact_summary(self):
        result = super().contact_summary()
        result["community_trial"] = {
            "shelter_total_portions": self.shelter_stock(), "peak_shelter_total_portions": self.peak_shelter_stock,
            "ground_piles": [{"cell": list(cell), "loose_portions": self.food.get(cell, 0),
                              "total_ground_portions": self.stock_at(cell)}
                             for cell in sorted(set(self.food) | {o.cell for o in self.objects.values()})
                             if self.stock_at(cell)],
            "carried_portions": sum(o.portions for o in self.objects.values() if o.holder is not None),
            "individuals": [self.community_stats(i) for i in range(2)]}
        return result


class CommunitySession(Session):
    def transition(self, before, action, after):
        if (self.goal is not None and self.goal.mode == "storage"
                and self.planned_action == action and action >= 4):
            success = (action == GATHER and after.carrying_food > before.carrying_food
                       or action == DROP and after.carrying_food < before.carrying_food)
            self.stats["storage_successes" if success else "storage_failures"] += 1
            if not success:
                self.cooldowns[self.goal] = after.tick+6
            self.goal, self.route, self.planned_action = None, (), None
        super().transition(before, action, after)


class CommunityLearner(FearLearner):
    action_names = COMMUNITY_ACTIONS

    def __init__(self, name, seed, drives=None):
        super().__init__(name, seed, drives)
        self.session = CommunitySession()

    @staticmethod
    def features(state, action):
        if action in (GATHER, ALARM):
            group = COMMUNITY_ACTIONS[action]
            return ((group, "bias"), (group, "food", state[3], state[23]),
                    (group, "need", state[0], state[1]), (group, "danger", state[36], state[48]),
                    (group, "peer", state[7] != 4, state[9] != 4))
        return FearLearner.features(state, action)

    def action_weights(self, state):
        weights = super().action_weights(state)
        weights[GATHER] *= 3. if state[3] and not state[23] and not state[26] else .03
        weights[ALARM] *= 1. if state[48] else .03
        return weights

    def knows_storage_actions(self, state, view):
        effects = self.experiences.keys() | self.demonstrations.keys()
        knows_drop = any(e[0] == DROP and e[-1] == "released" for e in effects)
        knows_gather = any(e[0] == GATHER and e[-1] == "food_collected" for e in effects)
        if not knows_drop:
            return False
        held_kind = state[23]
        if held_kind and held_kind != LOOSE_FOOD:
            return any(e[-1] in ("object_food_eaten", "consumed_food")
                       and held_kind in (e[1], e[4]) for e in effects)
        return bool(view.loose_eaten and knows_gather)

    def storage_goal(self, view, session):
        if view.elevated or max(view.needs) >= .78:
            return None
        paths = session.paths(view)
        piles = {cell: n for cell, n, _ in view.piles if n}
        places = {cell: (safe, risk, recovered, deposited)
                  for cell, safe, risk, recovered, deposited in view.places}

        def quality(cell):
            safe, risk, rested, deposited = places.get(cell, (0., 0., 0, 0))
            return min(3., piles.get(cell, 0)*.32)+2.*safe+min(.8, rested*.035)+min(.6, deposited*.12)-risk

        if view.carrying_food and view.carrying_from is not None:
            origin = view.carrying_from
            options = [(quality(cell)-.07*cost, cell, route) for cell, (cost, route) in paths.items()
                       if cell != origin and quality(cell) > quality(origin)+.15]
            if options:
                _, cell, route = max(options)
                return Goal(cell, "cache", DROP, "storage"), route
        if not view.carrying_food and view.loose_eaten and "held:9" not in view.tags:
            options = []
            for source in piles:
                if source not in paths:
                    continue
                cost, route = paths[source]
                if any(cell != source and quality(cell) > quality(source)+.3 for cell in paths):
                    options.append((quality(source)*.15-cost*.15, source, route))
            if options:
                _, cell, route = max(options)
                return Goal(cell, "food", GATHER, "storage"), route
        return None

    def planning_action(self, state, view, *, session=None, training=True, rng=None):
        session = self.session if session is None else session
        rng = self.rng if rng is None else rng
        if not isinstance(view, CommunityPerception):
            return super().planning_action(state, view, session=session, training=training, rng=rng)
        session.perceive(view)
        if (view.fear >= CAUTION_THRESHOLD and view.threat_cell is not None
                and state[7] != 4 and rng.random() < .08*self.drives.attachment):
            session.goal, session.route, session.planned_action = None, (), None
            session.last_decision_mode = "alarm"
            session.stats["alarm_decisions"] += 1
            return ALARM
        if (view.threat_cell is not None and view.fear >= CAUTION_THRESHOLD
                and max(view.needs) >= .88 and distance(view.position, view.threat_cell) >= 2.):
            action = PlanningLearner.planning_action(self, state, view, session=session, training=training, rng=rng)
            if action in (4, 5, 6) or (action < 4 and distance(neighbor(view.position, action), view.threat_cell) >= 1.5):
                session.stats["urgent_need_over_fear"] += 1
                return action
        if view.threat_cell is None or view.fear < CAUTION_THRESHOLD:
            if view.alarm_direction not in (4, view.heading) and rng.random() < .25*self.drives.curiosity:
                session.goal, session.route, session.planned_action = None, (), None
                session.last_decision_mode = "alarm_orientation"
                session.stats["alarm_orientation_decisions"] += 1
                return TURN_RIGHT if (view.alarm_direction-view.heading)%4 in (1, 2) else TURN_LEFT
            if ((view.carrying_food or not state[23])
                    and (session.goal is not None and session.goal.mode == "storage"
                         or rng.random() < .14*self.drives.survival)
                    and self.knows_storage_actions(state, view)):
                choice = self.storage_goal(view, session)
                if choice is not None and choice[0] not in session.cooldowns:
                    goal, route = choice
                    session.goal, session.route = goal, route
                    session.planned_action = route[0] if route else goal.action
                    session.last_decision_mode = "storage"
                    session.stats["storage_decisions"] += 1
                    return session.planned_action
        return super().planning_action(state, view, session=session, training=training, rng=rng)

    def fear_action(self, view, session, rng, mode):
        if isinstance(view, CommunityPerception) and not view.elevated and view.threat_cell is not None:
            paths = session.paths(view)
            candidates = [(safe/(1.+.25*paths[cell][0]), paths[cell][1]) for cell, safe, risk, _, _ in view.places
                          if safe >= .35 and risk < 1. and cell in paths and paths[cell][1]
                          and distance(neighbor(view.position, paths[cell][1][0]), view.threat_cell)
                              >= distance(view.position, view.threat_cell)]
            if candidates:
                _, route = max(candidates)
                session.goal, session.route, session.planned_action = None, (), None
                session.last_decision_mode = "learned_safe_place"
                session.stats["learned_safe_place_decisions"] += 1
                return route[0]
        return super().fear_action(view, session, rng, mode)

    def snapshot(self):
        return super().snapshot() | {"schema": "genesis-feature-q-v11-community"}
