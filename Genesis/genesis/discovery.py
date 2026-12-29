from collections import Counter
from math import log1p, sqrt

from .experiment import G
from .fauna import (
    FaunaHabitat, FaunaLearner, FAUNA_ACTIONS, SHELTER, clear_line,
)

DISCOVERY_ACTIONS = FAUNA_ACTIONS + ("watch_peer",)
WATCH_PEER = len(FAUNA_ACTIONS)
RESOURCE_MEMORY_TICKS = 240
DANGER_MEMORY_TICKS = 360
CAT_ALERT_TICKS = 24


class DiscoveryHabitat(FaunaHabitat):
    action_names = DISCOVERY_ACTIONS

    def __init__(self, seed, trial_limit=None, drives=None, gravity=G):
        super().__init__(seed, trial_limit=trial_limit, drives=drives, gravity=gravity)
        self.social_contacts = [Counter(), Counter()]
        self.social_sites = [{"food": {}, "water": {}} for _ in self.bodies]
        self.danger_memory = [{}, {}]
        self.danger_evidence = [0, 0]
        self.cat_alert_until = 0

    def cat_perceives_threat(self, animal):
        observed = (self.lion.alive and self.distance(animal.position, self.lion.position) <= 3.
                    and self.line_clear(animal.position, self.lion.position))
        if observed:
            self.cat_alert_until = self.ticks+CAT_ALERT_TICKS
        return observed and animal.position not in self.shelter

    def cat_stays_in_shelter(self, animal):
        return animal.position in self.shelter and self.ticks < self.cat_alert_until

    def detailed_peer_visible(self, index):
        seen, distance, _ = self.contact(index)
        return seen != 4 and distance <= 1

    def apply_object_action(self, index, action):
        if action != WATCH_PEER:
            return super().apply_object_action(index, action)
        self.social_contacts[index]["watch_attempts"] += 1
        seen, _, heard = self.contact(index)
        if seen != 4 or heard != 4:
            self.bodies[index].heading = seen if seen != 4 else heard

    def remember_danger(self, index, cell, strength):
        old = self.danger_memory[index].get(cell, (0, 0))
        self.danger_memory[index][cell] = (max(old[0], strength), self.ticks)
        self.danger_evidence[index] = max(self.danger_evidence[index], strength)
        self.social_contacts[index]["danger_experiences"] += 1

    def remember_social_site(self, index, resource, cell):
        self.social_sites[index][resource][cell] = self.ticks
        self.social_contacts[index]["observed_"+resource] += 1

    def resource_cue(self, index, resource):
        memory = self.social_sites[index][resource]
        pos = self.bodies[index].position
        for cell, tick in list(memory.items()):
            if self.ticks-tick >= RESOURCE_MEMORY_TICKS:
                del memory[cell]
        if not memory:
            return 4, 4
        cell = min(memory, key=lambda p: (self.distance(pos, p), -memory[p], p))
        distance = self.distance(pos, cell)
        return self.bearing(pos, cell), 0 if distance == 0 else 1 if distance <= 1 else 2 if distance <= 3 else 3

    def danger_cue(self, index):
        memory = self.danger_memory[index]
        pos = self.bodies[index].position
        for cell, (_, tick) in list(memory.items()):
            if self.ticks-tick >= DANGER_MEMORY_TICKS:
                del memory[cell]
        if not memory:
            return 4, 4, 0
        cell = min(memory, key=lambda p: (self.distance(pos, p), -memory[p][0], -memory[p][1], p))
        distance = self.distance(pos, cell)
        band = 0 if distance == 0 else 1 if distance <= 1 else 2 if distance <= 3 else 3
        return self.bearing(pos, cell), band, memory[cell][0]

    def observe(self, index):
        previous = super().observe(index)
        return (previous + self.resource_cue(index, "food") + self.resource_cue(index, "water")
                + self.danger_cue(index) + (self.danger_evidence[index],))

    def resource_effect(self, actor, action, context, label):
        effect = (action, *context, label)
        self.last_effects[actor].append(effect)
        self.experiments[actor][label] += 1
        self.first_effects[actor].add(effect)
        return effect

    def witnessed_resource(self, observer, actor, resource, effect, site):
        self.last_demonstrations[observer].append(effect)
        self.witnessed[observer][effect[-1]] += 1
        self.social_contacts[observer]["witnessed_"+resource] += 1
        if site is not None:
            self.remember_social_site(observer, resource, site)
        self.events.append(dict(tick=self.ticks, kind="watched_"+resource, actor=observer, target=actor))

    def step(self, actions):
        pre_visible = [self.detailed_peer_visible(i) for i in range(2)]
        pre_ate = [c["food_eaten"] for c in self.contacts]
        pre_drank = [c["water_drunk"] for c in self.contacts]
        pre_attacks = [c["lion_attacks"] for c in self.fauna_contacts]
        old_positions = [body.position for body in self.bodies]
        old_hands = self.hands.copy()
        old_loose = [self.food.get(pos, 0) for pos in old_positions]
        result = super().step(actions)
        post_visible = [self.detailed_peer_visible(i) for i in range(2)]
        for actor, body in enumerate(self.bodies):
            observer = 1-actor
            can_see = ((pre_visible[observer] or (actions[observer] == WATCH_PEER and post_visible[observer]))
                       and self.bodies[observer].alive
                       and self.line_clear(self.bodies[observer].position, body.position)
                       and self.distance(self.bodies[observer].position, body.position) <= 3.)
            if not can_see:
                for effect in self.last_demonstrations[observer]:
                    self.witnessed[observer][effect[-1]] -= 1
                    if not self.witnessed[observer][effect[-1]]:
                        del self.witnessed[observer][effect[-1]]
                self.last_demonstrations[observer].clear()
            elif actions[observer] == WATCH_PEER:
                for effect in self.last_effects[actor]:
                    if effect[-1] != "inspected" and effect not in self.last_demonstrations[observer]:
                        self.last_demonstrations[observer].append(effect)
                        self.witnessed[observer][effect[-1]] += 1
            if self.contacts[actor]["food_eaten"] > pre_ate[actor]:
                loose = (old_loose[actor] > self.food.get(old_positions[actor], 0)
                         or any(e[-1] == "table_food_eaten" for e in self.last_effects[actor]))
                context = (0, 0, 0, 0, 0) if loose else self.action_contexts[actor]
                effect = self.resource_effect(actor, 4, context, "consumed_food")
                if can_see:
                    self.witnessed_resource(observer, actor, "food", effect,
                                            body.position if old_hands[actor] is None else None)
            if self.contacts[actor]["water_drunk"] > pre_drank[actor]:
                effect = self.resource_effect(actor, 5, (0, 0, 0, 0, 0), "consumed_water")
                if can_see:
                    self.witnessed_resource(observer, actor, "water", effect,
                                            None if any(e[-1] == "vessel_water_drunk" for e in self.last_effects[actor]) else body.position)
            if self.fauna_contacts[actor]["lion_attacks"] > pre_attacks[actor]:
                self.remember_danger(actor, body.position, 2)
                if can_see:
                    self.remember_danger(observer, body.position, 1)
                    self.social_contacts[observer]["witnessed_attack"] += 1
        for i, body in enumerate(self.bodies):
            if actions[i] != WATCH_PEER:
                continue
            if body.alive and self.contact(i)[0] != 4:
                self.social_contacts[i]["watch_successes"] += 1
                self.resource_effect(i, WATCH_PEER, (0, 0, 0, 0, 0), "watched_peer")
                if self.last_demonstrations[i]:
                    self.social_contacts[i]["watch_with_demonstration"] += 1
                    for effect in self.last_demonstrations[i]:
                        self.resource_effect(i, WATCH_PEER, tuple(effect[1:6]), "watched_"+effect[-1])
        return result

    def experiment_stats(self, index):
        result = super().experiment_stats(index)
        result["social_learning"] = {
            "counters": dict(self.social_contacts[index]),
            "observed_resource_sites": {
                kind: [{"cell": list(cell), "last_seen_tick": tick} for cell, tick in sorted(sites.items())]
                for kind, sites in self.social_sites[index].items()
            },
            "lion_danger_evidence": self.danger_evidence[index],
            "danger_memory": [{"cell": list(cell), "severity": strength, "last_experienced_tick": tick}
                              for cell, (strength, tick) in sorted(self.danger_memory[index].items())],
        }
        return result

    def contact_summary(self):
        result = super().contact_summary()
        result["cat_alert_remaining_ticks"] = max(0, self.cat_alert_until-self.ticks)
        return result


class DiscoveryLearner(FaunaLearner):
    action_names = DISCOVERY_ACTIONS
    discount = .985
    trace_decay = .80

    def __init__(self, name, seed, drives=None):
        super().__init__(name, seed, drives)
        self.outcome_attempts = Counter()
        self.outcome_successes = Counter()
        self.failure_streak = Counter()
        self.observed_resources = Counter()

    def outcome_key(self, state, action):
        if action == 4:
            return (action, state[0], state[3], *state[20:27])
        if action == 5:
            return (action, state[1], state[4], state[26])
        if action == WATCH_PEER:
            return (action, int(state[7] != 4), state[8], int(state[9] != 4))
        if action >= 14:
            return (action, *state[20:27], state[34], state[36], state[40])
        return None

    def action_weights(self, state):
        weights = super().action_weights(state[:41])
        seen, distance, heard = state[7:10]
        opportunity = seen != 4 or heard != 4
        weights[WATCH_PEER] = .15+3.*self.drives.curiosity*int(opportunity)
        for action, possible in ((4, bool(state[3] or state[23] or state[25])),
                                 (5, bool(state[4]))):
            if possible:
                weights[action] *= 1.+min(2., self.drives.curiosity*sqrt(self.observed_resources[action]))
        for action in range(len(weights)):
            key = self.outcome_key(state, action)
            if key is not None:
                weights[action] /= 1.+.45*log1p(self.failure_streak[key])
        return weights

    def action(self, state, *, training=True, rng=None):
        rng = self.rng if rng is None else rng
        weights = self.action_weights(state)
        if training and rng.random() < self.epsilon:
            return rng.choices(range(len(self.action_names)), weights=weights, k=1)[0]
        values = self.action_values(state)
        for action in range(len(values)):
            key = self.outcome_key(state, action)
            if key is not None:
                values[action] -= min(.045, .008*log1p(self.failure_streak[key]))
        best = max(values)
        candidates = [i for i, value in enumerate(values) if value == best]
        return rng.choices(candidates, weights=[weights[i] for i in candidates], k=1)[0]

    @staticmethod
    def features(state, action):
        food_dir, food_dist, water_dir, water_dist, danger_dir, danger_dist, severity, lion_evidence = state[41:]
        base = state[:41]
        if action == WATCH_PEER:
            return (("watch_peer", "bias"), ("watch_peer", "visibility", state[7] != 4, state[8]),
                    ("watch_peer", "hearing", state[9] != 4), ("watch_peer", "need", max(state[:3])),
                    ("watch_peer", "danger", severity))
        features = FaunaLearner.features(base, action)
        if action < 4:
            def relative(direction):
                return (direction-action)%4 if direction < 4 else 4
            features += (("move", "seen_food_use", relative(food_dir), food_dist, state[0]),
                         ("move", "seen_water_use", relative(water_dir), water_dist, state[1]),
                         ("move", "remembered_danger", relative(danger_dir), danger_dist, severity),
                         ("move", "danger_place", danger_dist, severity, state[39]))
            if lion_evidence and state[35] != 4:
                features += (("move", "recognized_lion", relative(state[35]), state[36], lion_evidence),)
            return features
        features += ((DISCOVERY_ACTIONS[action], "experienced_danger", danger_dist, severity),)
        if lion_evidence and state[35] != 4:
            features += ((DISCOVERY_ACTIONS[action], "recognized_lion", state[36], lion_evidence),)
        return features

    def learn_experiment(self, state, action, survival_reward, next_state, terminal, reproduction_reward, effects):
        key = self.outcome_key(state, action)
        if key is not None:
            self.outcome_attempts[key] += 1
            if effects:
                self.outcome_successes[key] += 1
                self.failure_streak.pop(key, None)
            else:
                self.failure_streak[key] += 1
        super().learn_experiment(state, action, survival_reward, next_state, terminal, reproduction_reward, effects)

    def see_demonstration(self, effect):
        super().see_demonstration(effect)
        if effect[-1] in ("consumed_food", "consumed_water"):
            self.observed_resources[effect[0]] += 1

    def discovery_stats(self):
        return {
            "observed_resource_actions": {DISCOVERY_ACTIONS[action]: count for action, count in sorted(self.observed_resources.items())},
            "resource_repetitions_after_observation": {
                name: sum(count for effect, count in self.reproduced_demonstrations.items() if effect[-1] == label)
                for name, label in (("eat", "consumed_food"), ("drink", "consumed_water"))
            },
            "outcome_attempts": sum(self.outcome_attempts.values()),
            "outcome_successes": sum(self.outcome_successes.values()),
            "contexts_with_repeated_failure": sum(count >= 3 for count in self.failure_streak.values()),
            "max_failure_streak": max(self.failure_streak.values(), default=0),
            "discount": self.discount,
            "trace_decay": self.trace_decay,
        }

    def snapshot(self):
        result = super().snapshot()
        result["schema"] = "genesis-feature-q-v7-discovery"
        result["discovery"] = self.discovery_stats()
        result["outcome_memory"] = [
            {"context": list(key), "attempts": count, "successes": self.outcome_successes[key],
             "failure_streak": self.failure_streak[key]}
            for key, count in sorted(self.outcome_attempts.items())
        ]
        return result
