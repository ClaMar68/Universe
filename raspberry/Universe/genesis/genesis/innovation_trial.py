from collections import Counter
from dataclasses import dataclass, field, fields, replace
from math import hypot
from statistics import median
from random import Random

from .affect_trial import clamp
from .adaptation_trial import PROTECTION_THRESHOLD
from .fear_trial import distance
from .community_trial import GATHER
from .comfort_trial import MaterialObject
from .defense_trial import DEFENSE_ACTIONS
from .experiment import PhysicalObject, KINDS, DROP, TAKE, FOCUS, THROW
from .fear_trial import CAUTION_THRESHOLD
from .planning import Goal
from .rest_trial import REST
from .sequence_trial import public_context
from .social_trial import SocialHabitat, SocialLearner, SocialPerception, SocialSession, SHOW_ACTIONS
from .state_trial import object_cue
from .water_trial import Vessel, VESSEL, DIP, POUR

LEAF, FIBRE = 12, 13
KINDS.update({LEAF:"leaf",FIBRE:"plant_fibre"})
INNOVATION_ACTIONS = DEFENSE_ACTIONS + ("work_material","join_material","separate_material")
WORK, JOIN, SEPARATE = range(len(DEFENSE_ACTIONS),len(INNOVATION_ACTIONS))
TECH_ACTIONS = (WORK, JOIN, SEPARATE)
TECH_EFFECTS = ("material_work_progress","material_cavity_opened","material_folded",
                "material_joined","material_separated")
EMOTIONS = ("joy","satisfaction","confidence","surprise","hope","frustration","sadness")


@dataclass
class NaturalPart(PhysicalObject):
    area_m2: float = .03
    flexibility: float = .8
    permeability: float = .2
    folded: bool = False
    support_mass_kg: float = .15

    @property
    def material_cue(self):
        return "natural:"+("leaf" if self.kind==LEAF else "fibre")+(":folded" if self.folded else ":flat")

    def snapshot(self):
        return super().snapshot() | {"area_m2":self.area_m2,"flexibility":self.flexibility,
                                      "permeability":self.permeability,"folded":self.folded,"support_mass_kg":self.support_mass_kg}


@dataclass
class NaturalVessel(Vessel):
    material: str = "shell"
    potential_ml: int = 500
    dry_mass_kg: float = .09
    work_required: float = 1.
    work_done: float = 0.
    mouth_area_m2: float = .025
    seep_ml: int = 0
    components: list = field(default_factory=list)

    @property
    def cover_fraction(self):
        return clamp(sum(p.area_m2*(1.-p.permeability) for p in self.components)/max(.001,self.mouth_area_m2))

    @property
    def material_cue(self):
        band = "small" if self.potential_ml<350 else "medium" if self.potential_ml<900 else "large"
        form = "open" if self.capacity_ml else "worked" if self.work_done else "raw"
        return f"natural:{self.material}:{band}:{form}:"+("covered" if self.cover_fraction>=.65 else "uncovered")+(":joined" if self.components else ":single")

    def change_water(self,delta):
        super().change_water(delta)
        self.mass = self.dry_mass_kg + self.water_ml/1000. + sum(p.mass for p in self.components)

    def snapshot(self):
        return super().snapshot() | {"material":self.material,"potential_ml":self.potential_ml,
              "dry_mass_kg":self.dry_mass_kg,"work_done":self.work_done,"work_required":self.work_required,
              "mouth_area_m2":self.mouth_area_m2,"cover_fraction":self.cover_fraction,"seep_ml_per_tick":self.seep_ml,
              "components":[p.snapshot() for p in self.components]}


@dataclass
class MaterialAssembly(MaterialObject):
    base_mass_kg: float = 0.
    components: list = field(default_factory=list)

    @property
    def support_mass_kg(self):
        return sum(p.support_mass_kg for p in self.components if isinstance(p,NaturalPart))

    @property
    def material_cue(self):
        return super().material_cue+(":natural:assembly:joined" if self.components else ":natural:assembly:single")

    def refresh_mass(self):
        self.mass=self.base_mass_kg+sum(part.mass for part in self.components)

    def snapshot(self):
        return super().snapshot() | {"assembly_base_mass_kg":self.base_mass_kg,
                                      "components":[p.snapshot() for p in self.components]}


@dataclass(frozen=True)
class InnovationPerception(SocialPerception):
    technical_effect: tuple | None
    technical_witness: tuple | None
    peer_dead_visible: bool
    peer_contact: bool


class InnovationHabitat(SocialHabitat):
    revision = "32"
    action_names = INNOVATION_ACTIONS

    def __init__(self,seed,**kwargs):
        super().__init__(seed,**kwargs)
        self.innovation_counters = [Counter(),Counter()]
        self.technical_effect = [None,None]
        self.technical_witness = [None,None]
        self.natural_water_loss = Counter()
        shells = sorted((o for o in self.objects.values() if isinstance(o,Vessel)),key=lambda o:o.id)
        for obj,capacity in zip(shells,(220,350,500,220,350,500)):
            data = {f.name:getattr(obj,f.name) for f in fields(Vessel)}
            dry = .06+.00006*capacity
            data.update(capacity_ml=capacity,mass=dry)
            self.objects[obj.id] = NaturalVessel(**data,potential_ml=capacity,dry_mass_kg=dry,
                                                  mouth_area_m2=.018*(capacity/220)**(2/3))
        rng = Random(seed ^ 0x320C)
        x,y = self.water_cell
        excluded = set(self.shelter)|set(self.pond_cells)|set(self.boulder_cells)|{c for pair in self.entrances() for c in pair}
        candidates = sorted((a,b) for a in range(x-3,x+4) for b in range(y-3,y+4)
                            if a in self.cell_range() and b in self.cell_range() and (a,b) not in excluded
                            and (a,b) not in self.food)
        if len(candidates)<13:
            candidates = sorted((a,b) for a in self.cell_range() for b in self.cell_range()
                                if (a,b) not in excluded and (a,b) not in self.food)
        cells = rng.sample(candidates,13)
        specs = (("gourd",950,.14,.35,2.4,.032,0),
                 ("gourd",1400,.19,.38,3.2,.038,0),
                 ("gourd",1800,.25,.39,3.6,.045,0),
                 ("clay",350,.46,.15,1.8,.025,2),
                 ("clay",550,.65,.17,2.3,.030,3))
        for cell,(material,potential,dry,hard,work,mouth,seep) in zip(cells,specs):
            obj = NaturalVessel(self._next_id,VESSEL,cell,dry,hard,fracture_energy=2.9,
                capacity_ml=0,material=material,potential_ml=potential,dry_mass_kg=dry,
                work_required=work,mouth_area_m2=mouth,seep_ml=seep)
            self.objects[obj.id] = obj
            self._next_id += 1
        for n,cell in enumerate(cells[len(specs):]):
            leaf = n<5
            obj = NaturalPart(self._next_id,LEAF if leaf else FIBRE,cell,.012 if leaf else .025,.08,
                              area_m2=.045 if leaf else .012,flexibility=.9,
                              permeability=.15 if leaf else .75,support_mass_kg=.15 if leaf else .85)
            self.objects[obj.id] = obj
            self._next_id += 1
        self.natural_initial_mass = self.natural_mass()

    def natural_mass(self):
        return sum(o.dry_mass_kg+sum(p.mass for p in o.components) if isinstance(o,NaturalVessel)
                   else sum(p.mass for p in o.components if isinstance(p,NaturalPart)) if isinstance(o,MaterialAssembly)
                   else o.mass for o in self.objects.values() if isinstance(o,(NaturalVessel,NaturalPart,MaterialAssembly)))

    def solid_material_mass(self):
        return sum(o.base_mass_kg+sum(p.mass for p in o.components if isinstance(p,MaterialObject))
                   if isinstance(o,MaterialAssembly) else o.mass
                   for o in self.objects.values() if isinstance(o,MaterialObject))

    def make_assembly(self,obj):
        values={f.name:getattr(obj,f.name) for f in fields(MaterialObject)}
        new=MaterialAssembly(**values,base_mass_kg=obj.mass)
        self.objects[obj.id]=new
        return new

    def tech_effect(self,index,action,label,obj,before,after):
        self._effect(index,action,label,obj)
        self.technical_effect[index] = (action,label,obj.id,before,after)
        self.innovation_counters[index][label] += 1

    def detach_parts(self,obj):
        for part in obj.components:
            part.cell,part.height,part.holder = obj.cell,0.,None
            self.objects[part.id] = part
        obj.components.clear()
        if isinstance(obj,MaterialAssembly):
            obj.refresh_mass()
        else:
            obj.change_water(0)

    def _impact(self,index,action,target,energy):
        if isinstance(target,MaterialAssembly) and target.components:
            break_limit = max(.25,target.support_mass_kg*5.)
            fracture_risk = not target.fractured and energy>=.70*max(.15,target.fracture_energy)
            if energy>=break_limit or fracture_risk:
                self.detach_parts(target)
        super()._impact(index,action,target,energy)
        if isinstance(target,MaterialAssembly) and not target.components:
            target.base_mass_kg=target.mass
        if isinstance(target,NaturalVessel) and target.fractured and target.components:
            self.detach_parts(target)

    def _release(self,index,action,obj,cell,energy=0.):
        super()._release(index,action,obj,cell,energy)
        if isinstance(obj,(NaturalVessel,MaterialAssembly)) and action==THROW and obj.components:
            self.detach_parts(obj)

    def apply_object_action(self,index,action):
        if action not in TECH_ACTIONS:
            return super().apply_object_action(index,action)
        counter = self.innovation_counters[index]
        counter[self.action_names[action]+"_attempts"] += 1
        if self.elevation[index] or self.bodies[index].sleeping:
            return
        held = self.held(index)
        target = self.refresh_focus(index)
        if action==WORK:
            obj = held if isinstance(held,(NaturalVessel,NaturalPart)) else target
            if obj is None or (obj is not held and not self.reachable(index,obj)):
                return
            cue = object_cue(obj,obj is held)
            self.bodies[index].fatigue += .004
            if isinstance(obj,NaturalVessel) and not obj.fractured and not obj.capacity_ml:
                force = .65 if held is None or held is obj else .65+.5*held.hardness
                obj.work_done = min(obj.work_required,obj.work_done+force*(1.-.4*obj.hardness))
                if obj.work_done >= obj.work_required-1e-9:
                    obj.capacity_ml = obj.potential_ml
                    label = "material_cavity_opened"
                else:
                    label = "material_work_progress"
                self.tech_effect(index,action,label,obj,cue,object_cue(obj,obj is held))
            elif isinstance(obj,NaturalPart) and not obj.folded:
                obj.folded = True
                obj.area_m2 *= .5
                self.tech_effect(index,action,"material_folded",obj,cue,object_cue(obj,obj is held))
        elif action==JOIN:
            if target is None or held is None or not self.reachable(index,target):
                return
            if target.fractured or not target.portable:
                return
            if isinstance(target,NaturalVessel):
                valid = isinstance(held,NaturalPart) and held.flexibility>=.4 and target.capacity_ml>0 and len(target.components)<2
            elif isinstance(target,MaterialObject):
                parts = target.components if isinstance(target,MaterialAssembly) else []
                loose_part = isinstance(held,NaturalPart) and held.flexibility>=.4 and len(parts)<2
                bound_part = (isinstance(target,MaterialAssembly) and isinstance(held,MaterialObject)
                              and not isinstance(held,MaterialAssembly) and held.portable and len(parts)<2
                              and held.mass<=target.support_mass_kg and target.mass+held.mass<=2.5)
                valid = loose_part or bound_part
            else:
                valid = False
            if not valid:
                return
            before = object_cue(target)
            if isinstance(target,MaterialObject) and not isinstance(target,MaterialAssembly):
                target=self.make_assembly(target)
            held.holder = None
            self.hands[index] = None
            del self.objects[held.id]
            target.components.append(held)
            if isinstance(target,MaterialAssembly):
                target.refresh_mass()
            else:
                target.change_water(0)
            self.bodies[index].fatigue += .003
            self.tech_effect(index,action,"material_joined",target,before,object_cue(target))
        elif action==SEPARATE:
            obj = held if isinstance(held,(NaturalVessel,MaterialAssembly)) else target
            if not isinstance(obj,(NaturalVessel,MaterialAssembly)) or not obj.components or (obj is not held and not self.reachable(index,obj)):
                return
            before = object_cue(obj,obj is held)
            part = obj.components.pop()
            part.cell,part.height,part.holder = self.bodies[index].position,0.,None
            self.objects[part.id] = part
            if isinstance(obj,MaterialAssembly):
                obj.refresh_mass()
            else:
                obj.change_water(0)
            self.tech_effect(index,action,"material_separated",obj,before,object_cue(obj,obj is held))

    def planning_perception(self,index,state):
        view = super().planning_perception(index,state)
        body,peer = self.bodies[index],self.bodies[1-index]
        visible = view.awake and not peer.alive and peer.position in dict(self.visible_cells(body.position,body.heading)[0])
        dead_seen = bool(visible and hypot(body.position[0]-peer.position[0],body.position[1]-peer.position[1])<=3
                         and self.line_clear(body.position,peer.position))
        closed = {o.oid for o in view.objects if ":natural:" in o.cue and (":raw:" in o.cue or ":worked:" in o.cue)}
        held_closed = ":natural:" in view.held_cue and (":raw:" in view.held_cue or ":worked:" in view.held_cue)
        selected_closed = view.selected_vessel in closed or (":natural:" in view.selected_cue and
                          (":raw:" in view.selected_cue or ":worked:" in view.selected_cue))
        return InnovationPerception(**(vars(view)|{
            "vessels":tuple(v for v in view.vessels if v[0] not in closed),
            "held_vessel":None if held_closed else view.held_vessel,
            "selected_vessel":None if selected_closed else view.selected_vessel}),
            technical_effect=self.technical_effect[index] if view.awake else None,
            technical_witness=self.technical_witness[index] if view.awake else None,
            peer_dead_visible=dead_seen,peer_contact=bool(view.awake and (self.contact(index)[0]!=4 or self.contact(index)[2]!=4)))

    def step(self,actions):
        tick = self.ticks
        self.technical_effect = [None,None]
        self.technical_witness = [None,None]
        old = [b.position for b in self.bodies]
        seen = [self.visible_peer_context(i) if len(actions)==2 and actions[1-i] in TECH_ACTIONS else None for i in range(2)]
        actor_context = [(object_cue(self.selected(i)),object_cue(self.held(i),True)) for i in range(2)]
        result = super().step(actions)
        if self.ticks==tick:
            return result
        for observer in range(2):
            actor = 1-observer
            effect = self.technical_effect[actor]
            if seen[observer] is not None and effect and self.visible_peer_context(observer) is not None:
                if any(e[0]==effect[0] and e[-1]==effect[1] for e in self.last_demonstrations[observer]):
                    self.technical_witness[observer] = (self.ticks,effect[0],actor_context[actor],effect[1])
        for obj in self.objects.values():
            if isinstance(obj,MaterialAssembly):
                for part in obj.components:
                    part.cell,part.height = obj.cell,obj.height
                continue
            if not isinstance(obj,NaturalVessel):
                continue
            for part in obj.components:
                part.cell,part.height = obj.cell,obj.height
            if not obj.water_ml:
                continue
            seep = min(obj.water_ml,obj.seep_ml)
            if seep:
                obj.change_water(-seep)
                self.water_totals["seeped_ml"] += seep
                self.natural_water_loss["seeped_ml"] += seep
            if obj.holder is not None and old[obj.holder]!=self.bodies[obj.holder].position and obj.water_ml>obj.capacity_ml*.85:
                lost = min(obj.water_ml,round(obj.water_ml*.006*(1.-.85*obj.cover_fraction)))
                if lost:
                    obj.change_water(-lost)
                    self.water_totals["spilled_ml"] += lost
                    self.water_individuals[obj.holder]["spilled_ml"] += lost
                    self.natural_water_loss["motion_spilled_ml"] += lost
        if self.water_balance()!=self.source_initial_ml:
            raise RuntimeError("Water balance violated by natural materials")
        if abs(self.natural_mass()-self.natural_initial_mass)>1e-8:
            raise RuntimeError("Natural material mass balance violated")
        if abs(self.solid_material_mass()-self.material_initial_mass)>1e-8:
            raise RuntimeError("Solid material mass balance violated")
        return result

    def contact_summary(self):
        data = super().contact_summary()
        data["water_trial"]["seeped_ml"] = self.water_totals["seeped_ml"]
        total=self.solid_material_mass()
        data["comfort_trial"].update(material_current_mass_kg=total,material_mass_conserved=abs(total-self.material_initial_mass)<1e-8)
        data["innovation_world"] = {"initial_dry_mass_kg":self.natural_initial_mass,
            "current_dry_mass_kg":self.natural_mass(),"conserved":abs(self.natural_mass()-self.natural_initial_mass)<1e-8,
            "water_loss":dict(self.natural_water_loss),"individuals":[dict(c) for c in self.innovation_counters]}
        return data


def tech_context(view):
    return view.selected_cue,view.held_cue


def learning_context(view,action):
    return tech_context(view) if action in TECH_ACTIONS else public_context(view)


@dataclass
class InnovationSession(SocialSession):
    emotions: dict = field(default_factory=lambda:{k:0. for k in EMOTIONS})
    emotion_tick: int = -1
    emotion_event: dict = field(default_factory=dict)
    bereavement_seen: bool = False
    observed_skills: dict = field(default_factory=dict)
    imitation_records: dict = field(default_factory=dict)
    own_outcomes: Counter = field(default_factory=Counter)
    failed_outcomes: Counter = field(default_factory=Counter)
    retry_technology: dict = field(default_factory=dict)
    learned_volumes: dict = field(default_factory=dict)
    worked_objects: set = field(default_factory=set)
    validated_objects: set = field(default_factory=set)
    last_technology_at: int = -100
    ongoing_work: tuple | None = None
    last_learning_witness_tick: int = -1
    last_learning_event: dict = field(default_factory=dict)
    emotion_feedback: float = 0.

    @staticmethod
    def successful(before,action,after):
        if action in TECH_ACTIONS:
            e = getattr(after,"technical_effect",None)
            return e is not None and e[0]==action and e[1] in TECH_EFFECTS
        return SocialSession.successful(before,action,after)

    def perceive(self,view):
        super().perceive(view)
        if not isinstance(view,InnovationPerception) or not view.awake:
            return
        if view.tick>self.emotion_tick:
            elapsed = max(1,view.tick-self.emotion_tick)
            for k,rate in zip(EMOTIONS,(.978,.993,.999,.92,.995,.99,.999)):
                self.emotions[k] *= rate**elapsed
            self.emotion_tick = view.tick
        if view.peer_dead_visible and not self.bereavement_seen and self.last_peer_tick>=0:
            self.bereavement_seen = True
            self.emotions["sadness"] = clamp(self.emotions["sadness"]+.65)
            self.stats["emotion_observed_companion_loss"] += 1
            self.emotion_event = {"tick":view.tick,"kind":"observed_loss"}
        sample = view.witnessed_transition
        tech = view.technical_witness
        if view.tick<=self.last_learning_witness_tick:
            return
        witness = (sample.tick,sample.action,sample.before) if sample is not None and sample.tick==view.tick else (
                   (tech[0],tech[1],tech[2]) if tech is not None and tech[0]==view.tick else None)
        if witness is None:
            return
        tick,action,context = witness
        self.last_learning_witness_tick = tick
        key = action,context
        if key not in self.observed_skills:
            self.observed_skills[key] = {"tick":tick,"already_known":bool(self.own_outcomes[key]),
                                          "action_known":any(a==action for a,_ in self.own_outcomes),
                                          "observed_at":view.position}
            self.stats["learning_observed_actions"] += 1
        if not self.own_outcomes[key] and key not in self.imitation_records:
            self.observed_skills[key]["recent_tick"] = tick

    def update_emotions(self,before,action,after,success,known,attempts,failed):
        self.emotion_feedback = 0.
        e = self.emotions
        prediction = (known+1)/(attempts+2)
        if success:
            surprise = 1.-prediction
            novelty = 1./(1.+known)
            e["surprise"] = clamp(e["surprise"]+.35*surprise)
            e["joy"] = clamp(e["joy"]+.18*novelty+.10*surprise)
            e["confidence"] = clamp(e["confidence"]+.045*novelty)
            e["hope"] = clamp(e["hope"]+.025+.035*surprise)
            e["frustration"] *= .72
            self.emotion_feedback = .018*novelty*surprise
            self.stats["emotion_success_events"] += 1
            self.emotion_event = {"tick":after.tick,"kind":"success","action":action,"prediction_error":surprise}
        else:
            e["surprise"] = clamp(e["surprise"]+.20*prediction)
            e["frustration"] = clamp(e["frustration"]+.035+.045*prediction+.015*min(4,failed))
            e["confidence"] *= .985
            e["hope"] *= .975
            self.emotion_feedback = -.006*prediction
            self.stats["emotion_failed_attempts"] += 1
            self.emotion_event = {"tick":after.tick,"kind":"failure","action":action,"prediction_error":-prediction}
        relief = max(0.,max(before.needs)-max(after.needs))
        e["satisfaction"] = clamp(e["satisfaction"]+.22*relief)

    def transition(self,before,action,after):
        self.emotion_feedback = 0.
        valid = (isinstance(before,InnovationPerception) and isinstance(after,InnovationPerception)
                 and before.awake and after.tick==before.tick+1 and not after.micro_path
                 and after.injury<=before.injury+1e-8 and before.position==after.position)
        legacy = self.stats["social_observed_then_reproduced"]
        super().transition(before,action,after)
        if self.stats["social_observed_then_reproduced"]>legacy:
            self.stats["learning_signal_context_followup"] += 1
            self.stats["social_observed_then_reproduced"] = legacy
        if not valid:
            if isinstance(before,InnovationPerception) and isinstance(after,InnovationPerception) and after.injury>before.injury+1e-8:
                self.emotions["frustration"] = clamp(self.emotions["frustration"]+.12)
                self.emotions["hope"] *= .85
                self.stats["emotion_injury_events"] += 1
            return
        if action==REST:
            relief = max(0.,after.energy-before.energy)
            self.emotions["satisfaction"] = clamp(self.emotions["satisfaction"]+.12*relief)
            return
        if action not in (*SHOW_ACTIONS,*TECH_ACTIONS,POUR):
            return
        if action in (4,5) and before.needs[action-4]<.15:
            return
        key = action,learning_context(before,action)
        success = self.successful(before,action,after) or (action==POUR and before.selected_vessel is not None
                    and before.selected_vessel==after.selected_vessel and after.selected_water>before.selected_water)
        known,failed = self.own_outcomes[key],self.failed_outcomes[key]
        self.update_emotions(before,action,after,success,known,known+failed,failed)
        if not success:
            if action==WORK:
                self.ongoing_work = None
            self.failed_outcomes[key] += 1
            if action in TECH_ACTIONS and self.failed_outcomes[key]>=2:
                self.retry_technology[key] = after.tick+min(72,12*self.failed_outcomes[key])
            return
        self.own_outcomes[key] += 1
        record = self.observed_skills.get(key)
        if record is not None and not record["already_known"] and not known:
            recent = record.get("recent_tick",record["tick"])
            if before.tick-recent<=144:
                prior_action = record["action_known"] or any(a==action and c!=key[1] for a,c in self.own_outcomes)
                label = "observed_variant_application" if prior_action else "possible_first_imitation"
                self.imitation_records[key] = {"tick":after.tick,"position":before.position,"repeated":False,"kind":label}
                self.stats["learning_"+label] += 1
                self.last_learning_event = {"tick":after.tick,"kind":label,"action":action}
            else:
                self.stats["learning_late_first_success_unlinked"] += 1
        elif record is not None and record["already_known"] and not record.get("reapplied"):
            record["reapplied"] = True
            self.stats["learning_previously_known_reapplied"] += 1
        if not before.peer_contact and not self.last_decision_mode.startswith("social_"):
            for learned,r in self.imitation_records.items():
                if learned[0]!=action or r["repeated"] or before.tick-r["tick"]<12 or (r["kind"]=="observed_variant_application" and learned!=key):
                    continue
                r["repeated"] = True
                self.stats["learning_later_independent_application"] += 1
                self.stats["learning_context_transfer"] += int(before.position!=r["position"] or key!=learned)
                self.last_learning_event = {"tick":after.tick,"kind":"later_independent_application","action":action}
                break
        if action in TECH_ACTIONS:
            self.own_skills[(action,public_context(before))] += 1
            if self.last_decision_mode=="social_demonstrate":
                self.stats["social_successful_demonstrations"] += 1
                self.stats["social_demonstrated_to_attentive_peer"] += int(before.peer_attentive and after.peer_attentive)
            effect=after.technical_effect
            if effect and effect[1]=="material_work_progress":
                self.ongoing_work = effect[2],after.tick
            elif action==WORK:
                self.ongoing_work = None
            if effect and effect[1]=="material_cavity_opened":
                self.worked_objects.add(effect[2])
                self.stats["technology_self_created_cavity"] += 1
            if effect and effect[1]=="material_joined":
                self.stats["technology_self_joined_material"] += 1
                if ":assembly:" in effect[-1]:
                    self.stats["technology_solid_assembly_created_or_extended"] += 1
        if action==DIP and after.held_water>before.held_water and after.held_id is not None:
            oid = after.held_id
            previous = max(self.learned_volumes.values(),default=0)
            self.learned_volumes[oid] = max(after.held_water,self.learned_volumes.get(oid,0))
            if previous and after.held_water>previous:
                self.stats["technology_larger_fill_observed"] += 1
            if oid in self.worked_objects and oid not in self.validated_objects:
                self.validated_objects.add(oid)
                self.stats["technology_self_worked_container_validated"] += 1
                self.last_learning_event = {"tick":after.tick,"kind":"self_worked_container_filled","object_id":oid}

    def innovation_snapshot(self):
        def rows(model):
            def json_value(v):
                if isinstance(v, (tuple,list)):
                    return [json_value(x) for x in v]
                if isinstance(v,dict):
                    return {k:json_value(x) for k,x in v.items()}
                return v
            return [{"action":a,"context":json_value(c),**(json_value(v) if isinstance(v,dict) else {"count":v})}
                    for (a,c),v in model.items()]
        return {"emotions":dict(self.emotions),"last_emotion_event":dict(self.emotion_event),
                "observed_skills":rows(self.observed_skills),"imitation_records":rows(self.imitation_records),
                "own_successful_outcomes":rows(self.own_outcomes),"failed_outcomes":rows(self.failed_outcomes),
                "learned_fill_volumes_ml":[{"object_id":oid,"observed_ml":ml} for oid,ml in sorted(self.learned_volumes.items())],
                "worked_objects":sorted(self.worked_objects),"validated_objects":sorted(self.validated_objects),
                "last_learning_event":dict(self.last_learning_event),
                "counters":{k:v for k,v in self.stats.items() if k.startswith(("technology_","emotion_","learning_"))}}

    def snapshot(self):
        return super().snapshot() | {"innovation_v32":self.innovation_snapshot()}


class InnovationLearner(SocialLearner):
    action_names = INNOVATION_ACTIONS

    def __init__(self,name,seed,drives=None):
        super().__init__(name,seed,drives)
        self.session = InnovationSession()

    @staticmethod
    def features(state,action):
        if action not in TECH_ACTIONS:
            return SocialLearner.features(state,action)
        name = INNOVATION_ACTIONS[action]
        return ((name,"bias"),(name,"objects",state[49],state[50]),(name,"selected",state[49]),
                (name,"held",state[50]),(name,"need",state[:3]),(name,"reach",state[25]))

    def action_weights(self,state):
        weights = super().action_weights(state)
        natural = ":natural:" in state[49] or ":natural:" in state[50]
        for action in TECH_ACTIONS:
            weights[action] *= .45 if natural else .015
        return weights

    def learn_experiment(self,state,action,survival_reward,next_state,terminal,reproduction_reward,effects):
        bonus = 0.
        for effect in effects:
            self.experiences[effect] += 1
            if self.demonstrations[effect]:
                self.reproduced_demonstrations[effect] += 1
            bonus += .018/self.experiences[effect]
        self.learn(state,action,survival_reward,next_state,terminal,reproduction_reward,
                   sensory_bonus=max(-.025,min(.065,min(.045,bonus)+self.session.emotion_feedback)))

    def local_options(self,view,session):
        selected,held = tech_context(view)
        local_natural = any(":natural:" in cue for _,cue in view.local_objects)
        options = []
        if ":natural:" in selected or ":natural:" in held:
            options.append(WORK)
        if held and selected and (":natural:" in selected or ":natural:" in held):
            options.append(JOIN)
        if ":joined:" in held or ":joined:" in selected:
            options.append(SEPARATE)
        if local_natural:
            options.append(FOCUS)
            if not held and ":natural:" in selected:
                options.append(TAKE)
        if ":natural:" in held:
            options.append(DROP)
            if view.source_reachable:
                options.append(DIP)
        return [a for a in options if session.retry_technology.get((a,learning_context(view,a)),-1)<=view.tick
                and not session.blocked(view,a)]

    def showable(self,view,session):
        options = super().showable(view,session)
        if not isinstance(session,InnovationSession):
            return options
        options.extend(a for a in self.local_options(view,session) if a in TECH_ACTIONS
                       and session.own_outcomes[(a,learning_context(view,a))]>0
                       and session.shown_contexts.get((a,public_context(view)),-1)<=view.tick)
        return list(dict.fromkeys(options))

    def innovation_choice(self,view,session,rng):
        if (not view.awake or view.elevated or view.noticed_threat is not None or view.fear>=CAUTION_THRESHOLD
                or view.energy<=.35 or max(view.needs)>=.60 or session.pending_sequence or session.trip or session.food_trip
                or session.demonstration is not None or view.heard_signal or view.tick<=session.attending_until
                or self.drives.curiosity<=0):
            return None
        if session.ongoing_work:
            oid,tick = session.ongoing_work
            if (view.tick-tick<=3 and oid in (view.held_id,view.selected_id)
                    and rng.random()<clamp(.65*self.drives.curiosity+.25*session.emotions["hope"]+.25*session.emotions["joy"])):
                session.last_technology_at=view.tick
                session.stats["technology_progress_continuations"] += 1
                return self.select(session,Goal(view.position,"experienced_material_change",WORK,"technology_continue"),(),"technology_continue")
            if view.tick-tick>3:
                session.ongoing_work=None
        if view.tick-session.last_technology_at<3:
            return None
        options = self.local_options(view,session)
        if not options:
            return None
        e = session.emotions
        motivation = clamp(.20+.32*e["joy"]+.28*e["hope"]+.20*e["confidence"]-.32*e["frustration"]-.22*e["sadness"])
        if rng.random()>=self.drives.curiosity*motivation:
            return None
        weights=[]
        for a in options:
            key=a,learning_context(view,a)
            attempts=session.own_outcomes[key]+session.failed_outcomes[key]
            weights.append((1.+.6*session.own_outcomes[key]/max(1,attempts)+e["frustration"]/(1.+attempts))/(1.+.40*attempts))
        action=rng.choices(options,weights=weights,k=1)[0]
        session.last_technology_at=view.tick
        session.stats["technology_exploration_decisions"] += 1
        return self.select(session,Goal(view.position,"material_exploration",action,"technology_explore"),(),"technology_explore")

    def new_water_trip(self,state,view,session):
        if (not self.water_relief_samples or not self.knows("vessel_filled")
                or not self.knows("vessel_water_drunk")
                or not any(e[0] == DROP and e[4] == VESSEL and e[-1] == "released"
                           for e in self.experiences.keys() | self.demonstrations.keys())
                or max(view.needs) >= .65 or not view.source_sites):
            return None
        if view.held_vessel is None and state[23]:
            return None
        horizon = self.planning_horizon(session,view)
        if self.forecast(view.needs,horizon)[1] < .4:
            return None
        paths = session.paths(view)
        vessels = {oid:(cell,amount,broken) for oid,cell,amount,broken in view.vessels}
        options = []
        if not isinstance(session,InnovationSession):
            return super().new_water_trip(state,view,session)
        typical = median(session.learned_volumes.values()) if session.learned_volumes else None
        for _,cache,strength in self.suitable_caches(view,session,paths):
            stock_cells = {cache} | {c for c,s,*_ in view.protection if s >= PROTECTION_THRESHOLD and distance(c,cache) <= 2.}
            stock = sum(amount for cell,amount,broken in vessels.values() if cell in stock_cells and not broken)
            target = self.water_target(view,session,cache,horizon)
            missing = target-stock
            if missing < 150.:
                continue
            cache_paths = session.paths(replace(view,position=cache))
            sources = [c for c in view.source_sites if c in cache_paths]
            if view.source_reachable and view.position in cache_paths:
                sources = list(set(sources+[view.position]))
            if not sources:
                continue
            if view.held_vessel is not None:
                candidates = [(view.held_vessel,view.position,view.held_water)]
            else:
                candidates = [(oid,cell,amount) for oid,(cell,amount,broken) in vessels.items()
                              if not broken and cell in paths and not (cell in stock_cells and amount)]
            for oid,cell,amount in candidates:
                cost,route = paths[cell]
                if not self.safe_route(view,route):
                    continue
                if amount:
                    if cell not in cache_paths:
                        continue
                    source = None
                    trip_cost = cost+cache_paths[cell][0]+2.
                    ticks = session.travel_ticks(view,route)+session.travel_ticks(view,cache_paths[cell][1])+2
                else:
                    source_paths = paths if cell == view.position else session.paths(replace(view,position=cell))
                    available = [c for c in sources if c in source_paths]
                    if not available:
                        continue
                    source = min(available,key=lambda c:(source_paths[c][0]+cache_paths[c][0],c))
                    trip_cost = cost+source_paths[source][0]+cache_paths[source][0]+3.
                    ticks = (session.travel_ticks(view,route)+session.travel_ticks(view,source_paths[source][1])
                             +session.travel_ticks(view,cache_paths[source][1])+3)
                if ticks > 55 or max(self.forecast(view.needs,ticks)) >= .78:
                    continue
                volume = amount if amount else session.learned_volumes.get(oid,typical)
                benefit = min(1.,(min(missing,volume) if volume is not None else missing)*self.water_relief_per_ml)
                score = benefit+strength-.025*trip_cost
                if score > .10:
                    options.append((score,cache,oid,source,stock,target,ticks,volume))
        if not options:
            return None
        score,cache,oid,source,stock,target,ticks,volume = max(options,key=lambda o:(o[0],o[1],-o[2]))
        return {"cache":cache,"vessel":oid,"source":source,"start":view.tick,"progress":view.tick,
                "initial_stock_ml":stock,"estimated_target_ml":target,"estimated_trip_ticks":ticks,
                "horizon_ticks":horizon,"score":score,"estimated_transport_ml":volume}

    def planning_action(self,state,view,*,session=None,training=True,rng=None):
        session = self.session if session is None else session
        if isinstance(view,InnovationPerception) and isinstance(session,InnovationSession):
            session.perceive(view)
            choice=self.innovation_choice(view,session,self.rng if rng is None else rng)
            if choice is not None:
                return choice
        return super().planning_action(state,view,session=session,training=training,rng=rng)

    def snapshot(self):
        data=super().snapshot()
        data["matched_previous_observed_effects"]=data.pop("reproduced_observed_effects",[])
        return data | {"schema":"genesis-feature-q-v32-innovation","innovation_v32":self.session.innovation_snapshot()}
