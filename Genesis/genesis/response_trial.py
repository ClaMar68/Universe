from collections import Counter
from dataclasses import dataclass, field
from math import hypot
from random import Random

from .anticipation_trial import injury_band
from .causal_trial import CausalHabitat
from .defense_trial import DEFEND, wall_blocks
from .experiment import DROP
from .fauna import SHELTER
from .fear_trial import CAUTION_THRESHOLD
from .learning import METABOLIC_MINUTES_PER_TICK, clip
from .need_trial import NeedHabitat, NeedLearner, NeedSession
from .planning import Goal, neighbor
from .sequence_trial import SequencePerception

AWAKE_HEALING_PER_HOUR = .02
SLEEP_HEALING_PER_HOUR = .05
HEALING_NEED_LIMIT = .65


def distance(a,b):
    return hypot(a[0]-b[0], a[1]-b[1])


@dataclass(frozen=True)
class ResponsePerception(SequencePerception):
    contact_result: str | None
    observed_obstructions: tuple
    companion_guard: bool


class ResponseHabitat(NeedHabitat):
    def __init__(self, seed, **kwargs):
        super().__init__(seed, **kwargs)
        self.response_rng = Random(seed ^ 0x250A)
        self.response_counters = [Counter(), Counter()]
        self.response_contact = [None, None]
        self.chosen_actions = [None, None]
        self.ground_credit = [0., 0.]
        self.animal_ground_credit = {}
        self.obstruction_observations = [[], []]
        self.obstruction_events = Counter()

    def health_recovery(self, index):
        return 0.

    def injury_recovery(self, index):
        return 0.

    def floor_arrangement(self, cell):
        return tuple(obj for obj in self.objects.values()
                     if obj.cell == cell and obj.holder is None and obj.parent is None
                     and obj.height == 0. and obj.portable and not obj.portions)

    def floor_delay(self, cell):
        load = sum(min(2., obj.mass)*(.5+.5*obj.hardness) for obj in self.floor_arrangement(cell))
        return min(.40, max(0., load-1.5)*.045)

    def human_floor_clear(self,index,cell):
        delay = self.floor_delay(cell)
        if not delay:
            self.ground_credit[index] = 0.
            return True
        self.ground_credit[index] += 1.-delay
        if self.ground_credit[index] >= 1.-1e-12:
            self.ground_credit[index] -= 1.
            return True
        self.response_counters[index]["obstruction_delayed_walks"] += 1
        return False

    def can_move(self,index):
        if not super().can_move(index):
            return False
        b = self.bodies[index]
        return self.human_floor_clear(index,self.neighbor(b.position,b.heading))

    def can_enter_sprint_cell(self,index,cell):
        return self.human_floor_clear(index,cell)

    def can_enter_animal_cell(self, animal, cell):
        identity = getattr(animal,"identity",animal.species)
        delay = self.floor_delay(cell)
        if not delay:
            self.animal_ground_credit[identity] = 0.
            return True
        credit = self.animal_ground_credit.get(identity,0.)+1.-delay
        if credit >= 1.-1e-12:
            self.animal_ground_credit[identity] = credit-1.
            return True
        self.animal_ground_credit[identity] = credit
        self.obstruction_events[animal.species] += 1
        animal.counters["obstruction_delayed_moves"] += 1
        for i,b in enumerate(self.bodies):
            if (b.alive and not b.sleeping and animal.position in dict(self.visible_cells(b.position,b.heading)[0])
                    and cell in dict(self.visible_cells(b.position,b.heading)[0])):
                sample = (self.ticks, animal.species, cell, len(self.floor_arrangement(cell)))
                self.obstruction_observations[i].append(sample)
        return False

    def sprint_step(self,index,threat,phase):
        if self.chosen_actions[index] == DEFEND and distance(self.bodies[index].position,threat) <= 1.5:
            self.postures[index] = "defend"
            self.response_counters[index]["voluntary_guard_substeps"] += 1
            return False
        return super().sprint_step(index,threat,phase)

    def counter_leverage(self, held):
        return min(1., held.mass*(.3+.7*held.hardness)) if held is not None else 0.

    def lion_attack(self, prey, index, feedback):
        lion = self.lion
        if not lion.alive:
            return
        contact = (index is not None and prey.alive and not prey.sleeping
                   and not lion.cooldown and prey.position == lion.position
                   and prey.position not in self.shelter and self.elevation[index] <= 1.5
                   and self.chosen_actions[index] == DEFEND and self.postures[index] == "defend")
        if contact:
            m = self.response_counters[index]
            m["counter_attempts"] += 1
            held = self.held(index)
            leverage = self.counter_leverage(held)
            if held is not None:
                m["counter_with_object"] += 1
            other = self.bodies[1-index]
            support = (other.alive and not other.sleeping and self.chosen_actions[1-index] == DEFEND
                       and self.postures[1-index] == "defend" and distance(other.position,prey.position) <= 1.
                       and self.line_clear(other.position,prey.position))
            if support:
                m["counter_with_companion"] += 1
            capacity = max(.08,prey.energy)*(1.-.75*self.survival[index].injury)
            chance = (.10+.30*leverage+.08*support)*capacity
            prey.fatigue = clip(prey.fatigue+.012)
            if self.response_rng.random() < chance:
                damage = min(lion.health,(.008+.038*leverage)*capacity)
                lion.health = clip(lion.health-damage)
                lion.damage["counter"] += damage
                lion.counters["counter_contacts"] += 1
                lion.cooldown = 3
                lion.behavior = "repelled" if lion.alive else "dead"
                options = list(self.animal_neighbors(lion,lion.position)) if lion.alive else []
                away = [(distance(cell,prey.position),cell) for _,cell in options
                        if cell != other.position or not other.alive]
                if away:
                    CausalHabitat.move_animal(self,lion,max(away)[1])
                m["counter_successes"] += 1
                m["counter_damage"] += damage
                self.response_contact[index] = "repelled"
                self.events.append(dict(tick=self.ticks,kind="counter_repelled",actor=index,target=None,animal="lion"))
                return
            m["counter_failures"] += 1
            self.response_contact[index] = "failed"
        super().lion_attack(prey,index,feedback)

    def regenerate(self,index,attacked,feedback,slept=None):
        b,m = self.bodies[index],self.survival[index]
        if (not b.alive or attacked or self.micro_paths[index]
                or max(b.hunger,b.thirst) >= HEALING_NEED_LIMIT):
            return
        slept = b.sleeping if slept is None else slept
        rate = (SLEEP_HEALING_PER_HOUR if slept else AWAKE_HEALING_PER_HOUR)*METABOLIC_MINUTES_PER_TICK/60.
        health = min(rate,1.-b.health)
        injury = min(rate,m.injury)
        b.health += health
        m.injury -= injury
        if health or injury:
            c = self.response_counters[index]
            c["healing_sleep_ticks" if slept else "healing_awake_ticks"] += 1
            c["health_recovered"] += health
            c["injury_recovered"] += injury
            if injury:
                m.counters["recovery_ticks"] += 1
            feedback[index] += 2.*health

    def step(self,actions):
        self.chosen_actions = list(actions)
        self.response_contact = [None,None]
        self.obstruction_observations = [[],[]]
        prior = [b.cumulative_damage["lion"] for b in self.bodies]
        sleep_ticks = [c["sleep_ticks"] for c in self.rest_counters]
        feedback = list(super().step(actions))
        for i,b in enumerate(self.bodies):
            self.regenerate(i,b.cumulative_damage["lion"] > prior[i] or self.response_contact[i] is not None,feedback,
                            self.rest_counters[i]["sleep_ticks"] > sleep_ticks[i])
        return tuple(feedback)

    def planning_perception(self,index,state):
        view = super().planning_perception(index,state)
        peer = self.bodies[1-index]
        guard = (view.awake and peer.alive and not peer.sleeping and self.postures[1-index] == "defend"
                 and self.detailed_peer_visible(index))
        return ResponsePerception(**vars(view),contact_result=self.response_contact[index] if view.awake else None,
                                  observed_obstructions=tuple(self.obstruction_observations[index]) if view.awake else (),
                                  companion_guard=bool(guard))

    def contact_summary(self):
        return super().contact_summary() | {"response_trial": {
            "awake_healing_per_hour": AWAKE_HEALING_PER_HOUR,
            "sleep_healing_per_hour": SLEEP_HEALING_PER_HOUR,
            "individuals": [dict(c) for c in self.response_counters],
            "animal_obstruction_delays": dict(self.obstruction_events),
        }}


@dataclass
class ResponseSession(NeedSession):
    tactics: dict = field(default_factory=dict)
    obstructions: Counter = field(default_factory=Counter)
    last_obstruction_tick: int = -1
    placement_retry: dict = field(default_factory=dict)

    @staticmethod
    def tactic_context(view):
        return view.held_cue,injury_band(view.injury),view.companion_guard

    def perceive(self,view):
        super().perceive(view)
        if not isinstance(view,ResponsePerception) or not view.awake:
            return
        for tick,species,cell,count in view.observed_obstructions:
            if tick > self.last_obstruction_tick:
                self.obstructions[species,cell,count] += 1
                self.stats["response_observed_obstructions"] += 1
        if view.observed_obstructions:
            self.last_obstruction_tick = max(self.last_obstruction_tick,max(e[0] for e in view.observed_obstructions))

    def transition(self,before,action,after):
        if (isinstance(before,ResponsePerception) and isinstance(after,ResponsePerception)
                and before.awake and before.noticed_threat is not None and after.tick == before.tick+1):
            success = None
            if action == DEFEND and after.contact_result is not None:
                success = after.contact_result == "repelled"
            elif action < 4 and after.awake:
                if after.injury > before.injury+1e-8:
                    success = False
                elif after.position != before.position:
                    success = (distance(after.position,before.noticed_threat)>distance(before.position,before.noticed_threat)
                               or wall_blocks(before.noticed_threat,after.position,before.cover_edges))
            if success is not None:
                key = self.tactic_context(before), "guard" if action == DEFEND else "retreat"
                evidence = self.tactics.setdefault(key,Counter())
                evidence["attempts"] += 1
                evidence["successes"] += int(success)
                self.stats["response_tactic_samples"] += 1
        super().transition(before,action,after)

    def score(self,view,tactic):
        evidence = self.tactics.get((self.tactic_context(view),tactic),{})
        return (evidence.get("successes",0)+1.)/(evidence.get("attempts",0)+2.)

    def snapshot(self):
        return super().snapshot() | {"response_learning": {
            "tactics": [{"context":list(ctx),"tactic":t,**dict(e)} for (ctx,t),e in sorted(self.tactics.items())],
            "observed_obstructions": [{"species":species,"cell":list(cell),"objects":count,"observations":n}
                                       for (species,cell,count),n in sorted(self.obstructions.items())],
        }}


class ResponseLearner(NeedLearner):
    def __init__(self,name,seed,drives=None):
        super().__init__(name,seed,drives)
        self.session = ResponseSession()

    def planning_action(self,state,view,*,session=None,training=True,rng=None):
        session = self.session if session is None else session
        rng = self.rng if rng is None else rng
        if (isinstance(view,ResponsePerception) and isinstance(session,ResponseSession) and view.awake
                and self.drives.survival > 0):
            session.perceive(view)
            threat = view.noticed_threat
            if threat is not None and distance(view.position,threat) <= 2. and not view.elevated:
                escapes = [a for a in range(4) if not view.walls & (1<<a)
                           and self.safe_route(view,(a,))
                           and (distance(neighbor(view.position,a),threat)>distance(view.position,threat)
                                or wall_blocks(threat,neighbor(view.position,a),view.cover_edges))]
                guard = session.score(view,"guard")*(1.-.65*view.injury)
                retreat = session.score(view,"retreat") if escapes else 0.
                explore = training and rng.random() < .18*self.drives.curiosity
                if distance(view.position,threat) <= 1.5 and (not escapes or guard > retreat+.12 or explore):
                    session.pending_sequence = None
                    session.stats["response_guard_choices"] += 1
                    return self.select(session,Goal(view.position,"near_threat",DEFEND,"response_guard"),(),"response_guard")
            elif (training and threat is None and view.fear < CAUTION_THRESHOLD and not view.elevated
                  and max(view.needs) < .50 and view.held_cue and self.knows("released")
                  and session.obstructions and rng.random() < .22*self.drives.curiosity):
                paths = session.paths(view)
                cells = {cell for species,cell,count in session.obstructions if species == "lion"
                         and count >= 2 and session.obstructions[species,cell,count] >= 1}
                options = [(paths[cell][0],cell,paths[cell][1]) for cell in cells if cell in paths
                           and session.placement_retry.get(cell,-1) <= view.tick
                           and self.safe_route(view,paths[cell][1])]
                if options:
                    _,cell,route = min(options)
                    if not route:
                        session.placement_retry[cell] = view.tick+48
                    return self.select(session,Goal(cell,"observed_obstruction",DROP,"response_placement"),route,"response_placement")
        return super().planning_action(state,view,session=session,training=training,rng=rng)

    def snapshot(self):
        return super().snapshot() | {"schema":"genesis-feature-q-v25-response"}
