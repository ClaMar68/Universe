from collections import Counter
from random import Random

from .climate_trial import DAY_TICKS
from .experiment import KINDS, TREE, FRUIT, TAKE, DROP, THROW, INSPECT
from .food_chain_trial import Sheep
from .learning import clip
from .night_trial import NightHabitat, NightLearner, NightFlame
from .planning import neighbor

FOREST_LITTER = 18
KINDS[FOREST_LITTER] = "forest_litter"


class WildfireHabitat(NightHabitat):
    revision = "36"

    def __init__(self, seed, **kwargs):
        self.wildfire_rng = Random(seed ^ 0x36F17)
        self.wildfire_patch = frozenset()
        self.wildfire_ignition_tick = 3*DAY_TICKS//4
        self.wildfire_started = None
        self.wildfire_ended = None
        self.wildfire_counts = Counter()
        self.wildfire_individuals = [Counter(),Counter()]
        self.wildfire_ignitions = {}
        self.wildfire_flame_ids = set()
        self.wildfire_carried_ids = set()
        self.scorched_cells = set()
        self.scorched_tree_ids = set()
        self.exposure_ticks = Counter()
        self.litter_initial_kg = 0.
        self.litter_loaded_kg = 0.
        self._smoke_cache = {}
        super().__init__(seed, **kwargs)
        excluded = self.boulder_cells | self.shelter | self.pond_cells
        candidates = []
        for x in self.cell_range():
            for y in self.cell_range():
                cells = frozenset((x+dx,y+dy) for dx in range(4) for dy in range(4))
                if not cells <= self.forest_cells or cells & excluded:
                    continue
                if not any(neighbor(c,d) in self.clearing for c in cells for d in range(4)):
                    continue
                trees = len(cells & self.tree_cells)
                if trees>=2:
                    proximity = min(self.distance(c,shore) for c in cells for shore in self.shore)
                    viewable = sum(any(self.distance(c,shore)<=6. and self.line_clear(shore,c) for shore in self.shore) for c in cells)
                    candidates.append((proximity,trees,viewable,tuple(sorted(cells))))
        if not candidates:
            raise RuntimeError("No suitable forest-edge test area")
        nearest = min(d for d,_,_,_ in candidates)
        suitable = [(v,n,c) for d,n,v,c in candidates if d<=nearest+1.]
        best = max((v,n) for v,n,_ in suitable)
        self.wildfire_patch = frozenset(self.wildfire_rng.choice([c for v,n,c in suitable if (v,n)==best]))
        for cell in sorted(self.wildfire_patch):
            mass = self.wildfire_rng.uniform(.7,1.8)
            self.add(FOREST_LITTER,cell,mass,.12,portable=False)
            self.litter_initial_kg += mass

    def fuel_object(self,obj):
        return super().fuel_object(obj) or (obj is not None and obj.kind==FOREST_LITTER and obj.holder is None)

    def take_fuel(self,obj):
        if obj is not None and obj.kind==FOREST_LITTER:
            self.litter_loaded_kg += obj.mass
        return super().take_fuel(obj)

    def ignite(self,cell,source,index=None):
        fire = super().ignite(cell,source,index)
        if fire is not None:
            self._smoke_cache.clear()
            if cell in self.wildfire_patch:
                self.wildfire_ignitions.setdefault(cell,(self.ticks,fire.id))
                self.wildfire_flame_ids.add(fire.id)
                self.wildfire_counts["patch_ignitions"] += 1
        return fire

    def extinguish(self,fire):
        super().extinguish(fire)
        self._smoke_cache.clear()

    def smoke_at(self,cell):
        if not self.wildfire_patch or not self.flames:
            return 0.
        if cell not in self._smoke_cache:
            smoke = 0.
            for c,f in self.flames.items():
                if c not in self.wildfire_patch:
                    continue
                d = self.distance(cell,c)
                if d<=7.:
                    strength = min(1.,f.fuel_kg/.35)*(.18 if f.ember else 1.)
                    smoke += .52*strength/(1.+.55*d*d)
            self._smoke_cache[cell] = min(1.,smoke)*(.30 if cell in self.shelter else 1.)
        return self._smoke_cache[cell]

    def vision_range(self,cell,species="human"):
        return super().vision_range(cell,species)*(1.-.72*self.smoke_at(cell))

    def observe(self,index):
        state = super().observe(index)
        b = self.bodies[index]
        smoke = self.smoke_at(b.position)
        if b.alive and not b.sleeping and smoke>=.08:
            return (*state[:-1],state[-1]+(":dense_smoke" if smoke>=.5 else ":smoke"))
        return state

    def scorch(self,cell):
        if cell in self.scorched_cells:
            return
        self.scorched_cells.add(cell)
        for obj in self.objects.values():
            if obj.cell!=cell or obj.holder is not None:
                continue
            if obj.kind==TREE:
                self.scorched_tree_ids.add(obj.id)
                obj.fractured = True
                obj.climbable = False
            elif obj.kind==FRUIT and obj.parent is not None and obj.portions:
                self.wildfire_counts["burnt_fruit_portions"] += obj.portions
                self.plant_spoiled += obj.portions
                obj.portions = 0
        self.events.append(dict(tick=self.ticks,kind="forest_scorched",actor=None,target=None,cell=list(cell)))

    def start_wildfire(self):
        if self.wildfire_started is not None or self.ticks<self.wildfire_ignition_tick or self.rain>.7:
            return
        available = sorted(c for c in self.wildfire_patch if c not in self.flames
                           and any(o.cell==c and self.fuel_object(o) for o in self.objects.values()))
        if not available:
            return
        first = min(available,key=lambda c:(min(self.distance(c,shore) for shore in self.shore),c))
        fire = self.ignite(first,"forest_test")
        if fire is not None:
            self.wildfire_started = self.ticks
            self.events.append(dict(tick=self.ticks,kind="forest_test_started",actor=None,target=None,cell=list(first)))

    def tick_fire(self):
        self._smoke_cache.clear()
        self.start_wildfire()
        super().tick_fire()
        if self.wildfire_started is not None and self.ticks%6==0 and self.rain<.7:
            sources = [c for c,f in self.flames.items() if c in self.wildfire_patch and not f.ember and f.fuel_kg>.18]
            available = {o.cell for o in self.objects.values() if o.kind==FOREST_LITTER and self.fuel_object(o)}
            frontier = sorted({neighbor(c,d) for c in sources for d in range(4)}
                              & available - self.flames.keys())
            for cell in frontier:
                if self.wildfire_rng.random()<.30*(1.-self.rain):
                    self.ignite(cell,"forest_spread")
        self._smoke_cache.clear()
        active = {c for c,f in self.flames.items() if c in self.wildfire_patch and not f.ember}
        for c in sorted(active):
            self.exposure_ticks[c] += 1
            if self.exposure_ticks[c]>=12:
                self.scorch(c)
        self.wildfire_counts["active_patch_cell_ticks"] += len(active)
        self.wildfire_counts["peak_active_patch_cells"] = max(self.wildfire_counts["peak_active_patch_cells"],len(active))
        if self.wildfire_started is not None and self.wildfire_ended is None and not any(c in self.wildfire_patch for c in self.flames):
            self.wildfire_ended = self.ticks
            self.events.append(dict(tick=self.ticks,kind="forest_test_ended",actor=None,target=None))

    def sheep_threat(self,sheep):
        threat = super().sheep_threat(sheep)
        if threat is not None:
            return threat
        if self.smoke_at(sheep.position)>.35 or self.heat_at(sheep.position)>15.:
            sources = [c for c in self.flames if c in self.wildfire_patch and self.distance(c,sheep.position)<=4.]
            return min(sources,key=lambda c:self.distance(c,sheep.position),default=None)
        return None

    def update_thermal(self,actions):
        rewards = super().update_thermal(actions)
        for i,b in enumerate(self.bodies):
            if not b.alive:
                continue
            counts = self.wildfire_individuals[i]
            smoke = self.smoke_at(b.position)
            if smoke>=.08:
                counts["smoke_exposure_ticks"] += 1
            if not b.sleeping and (any(c in self.wildfire_patch for c in self.flames) or
                                    any(self.distance(b.position,c)<=6. for c in self.scorched_cells)):
                visible = dict(self.visible_cells(b.position,b.heading)[0])
                if any(c in visible for c in self.flames if c in self.wildfire_patch):
                    counts["visible_forest_fire_ticks"] += 1
                if self.scorched_cells.intersection(visible):
                    counts["visible_scorched_ground_ticks"] += 1
            if b.position in self.scorched_cells:
                counts["scorched_ground_visits_ticks"] += 1
            if b.position in self.wildfire_patch and b.position in self.flames:
                counts["inside_fire_cell_ticks"] += 1
            harm = .0018*max(0.,smoke-.20)
            if not harm:
                continue
            counts["smoke_damage"] += harm
            b.cumulative_damage["smoke"] += harm
            b.health = clip(b.health-harm)
            rewards[i] -= 2*harm
            if not b.alive:
                b.sleeping = b.signaling = False
                b.offer = 0
                b.resting_on = None
                self.elevation[i] = 0.
                held = self.held(i)
                if held is not None:
                    held.holder,held.height,held.cell = None,0.,b.position
                    self.hands[i] = None
                self.events.append(dict(tick=self.ticks,kind="smoke_death",actor=i,target=None))
        for animal in self.animals:
            if not animal.alive:
                continue
            smoke = self.smoke_at(animal.position)
            heat = self.heat_at(animal.position) if animal.position in self.wildfire_patch else 0.
            harm = .0015*max(0.,smoke-.2)+.003*int(heat>25.)
            if harm:
                animal.damage["wildfire"] += harm
                animal.health = clip(animal.health-harm)
                animal.counters["wildfire_exposure_ticks"] += 1
                if not animal.alive:
                    if isinstance(animal,Sheep):
                        self.sheep_died(animal,"wildfire")
                    else:
                        animal.behavior = "dead"
                        self.animal_event(animal,"animal_died_wildfire")
        return rewards

    def apply_object_action(self,index,action):
        held = self.held(index)
        target = self.refresh_focus(index) if action in (TAKE,INSPECT) else None
        patch_target = isinstance(target,NightFlame) and target.id in self.wildfire_flame_ids and self.reachable(index,target)
        patch_held = isinstance(held,NightFlame) and held.id in self.wildfire_carried_ids
        super().apply_object_action(index,action)
        counts = self.wildfire_individuals[index]
        if action==INSPECT and patch_target:
            counts["forest_fire_inspections"] += 1
        if action==TAKE and patch_target and held is None:
            counts["forest_fire_take_attempts"] += 1
            acquired = self.held(index)
            if isinstance(acquired,NightFlame):
                self.wildfire_carried_ids.add(acquired.id)
                counts["forest_fire_branch_taken"] += 1
        if action in (DROP,THROW) and patch_held and self.held(index) is None:
            counts["forest_fire_branch_released"] += 1

    def step(self,actions):
        if len(actions)!=2:
            return super().step(actions)
        origins = [b.position for b in self.bodies]
        target = [None,None]
        for i,b in enumerate(self.bodies):
            if b.alive and not b.sleeping and type(actions[i]) is int and 0<=actions[i]<4 and self.flames:
                visible = dict(self.visible_cells(b.position,b.heading)[0])
                candidates = [c for c in self.flames if c in self.wildfire_patch and c in visible]
                if candidates:
                    target[i] = min(candidates,key=lambda c:(self.distance(origins[i],c),c))
        result = super().step(actions)
        for i,b in enumerate(self.bodies):
            if target[i] is not None and b.position!=origins[i]:
                before = self.distance(origins[i],target[i])
                after = self.distance(b.position,target[i])
                if before!=after:
                    label = "moves_toward_visible_fire" if after<before else "moves_away_from_visible_fire"
                    self.wildfire_individuals[i][label] += 1
        return result

    def contact_summary(self):
        result = super().contact_summary()
        remaining = sum(o.mass for o in self.objects.values() if o.kind==FOREST_LITTER)
        result["wildfire_v36"] = {
            "scheduled_tick":self.wildfire_ignition_tick,"started_tick":self.wildfire_started,
            "ended_tick":self.wildfire_ended,"patch_cells":[list(c) for c in sorted(self.wildfire_patch)],
            "patch_area_m2":4*len(self.wildfire_patch),"scorched_cells":[list(c) for c in sorted(self.scorched_cells)],
            "scorched_area_m2":4*len(self.scorched_cells),"scorched_tree_ids":sorted(self.scorched_tree_ids),
            "ignition_history":[{"cell":list(c),"tick":t,"object_id":oid} for c,(t,oid) in sorted(self.wildfire_ignitions.items())],
            "carried_branch_ids":sorted(self.wildfire_carried_ids),
            "counters":dict(self.wildfire_counts),
            "litter_kg":{"initial":self.litter_initial_kg,"loaded":self.litter_loaded_kg,"remaining":remaining,
                         "conserved":abs(self.litter_initial_kg-self.litter_loaded_kg-remaining)<1e-8},
            "individuals":[dict(counts)|{"local_smoke":self.smoke_at(b.position),
                                         "fire_observed":counts["visible_forest_fire_ticks"]>0}
                           for counts,b in zip(self.wildfire_individuals,self.bodies)]}
        return result


class WildfireLearner(NightLearner):
    def snapshot(self):
        return super().snapshot() | {"schema":"genesis-feature-q-v36-wildfire"}
