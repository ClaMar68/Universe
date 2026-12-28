import json
import unittest
from dataclasses import replace
from random import Random

from genesis.causal_trial import (
    CausalHabitat, CausalLearner, CausalSession, RefugeEvidence, EVIDENCE_THRESHOLD,
    LION_RETRY_LIMIT, LION_PASSAGE_AVOID_TICKS,
)
from genesis.community_trial import CommunityHabitat
from genesis.fauna import MEAT, DOOR_IN, DOOR_OUT
from genesis.life_benchmark import BenchmarkPair, evaluate_pair
from genesis.rest_trial import REST


class CausalTests(unittest.TestCase):
    def controlled(self):
        env = CausalHabitat(123)
        env.cat.health = 0.
        for obj in env.objects.values():
            if obj.kind == MEAT:
                obj.portions = 0
        env.bodies[0].position, env.bodies[1].position = DOOR_OUT, (8, 8)
        env.bodies[0].heading = 1
        env.lion.position = DOOR_OUT
        env.lion.heading = 3
        env.lion.hunger = .9
        env.lion.thirst = .1
        env.lion.fatigue = .1
        return env

    def test_world_unchanged_and_no_preinstalled_refuge(self):
        old = CommunityHabitat(10000)
        env = CausalHabitat(10000)
        self.assertEqual(env.food, old.food)
        self.assertEqual(env.water, old.water)
        self.assertEqual([o.snapshot() for o in env.objects.values()],
                         [o.snapshot() for o in old.objects.values()])
        self.assertEqual(env.food_remaining(), 50)
        for i in range(2):
            self.assertFalse(env.causal[i].refuge)
            view = env.planning_perception(i, env.observe(i))
            self.assertFalse(view.refuges)
        self.assertIsInstance(BenchmarkPair(version=12).env, CausalHabitat)

    def test_real_failed_crossing_audible_and_witnessed(self):
        env = self.controlled()
        env.bodies[1].position = (3, 1)
        env.bodies[1].heading = 3
        env.learn_threat(0, "lion", DOOR_OUT, True)
        env.step((3, REST))
        self.assertEqual(env.bodies[0].position, DOOR_IN)
        self.assertEqual(env.lion.position, DOOR_OUT)
        self.assertEqual(env.lion.counters["blocked_passage_attempts"], 1)
        self.assertEqual(env.fauna_contacts[0]["lion_attacks"], 0)
        self.assertEqual(env.causal[0].refuge[DOOR_IN].direct_audible, 1)
        self.assertEqual(env.causal[1].refuge[DOOR_IN].witnessed, 1)
        self.assertGreaterEqual(env.causal[0].refuge[DOOR_IN].confidence, EVIDENCE_THRESHOLD)
        self.assertGreaterEqual(env.causal[1].refuge[DOOR_IN].confidence, EVIDENCE_THRESHOLD)

    def test_distant_peer_does_not_receive_knowledge(self):
        env = self.controlled()
        env.learn_threat(0, "lion", DOOR_OUT, True)
        env.step((3, REST))
        self.assertTrue(env.causal[0].refuge)
        self.assertFalse(env.causal[1].refuge)
        self.assertFalse(env.causal[1].counters["visible_barrier_attempts"])
        self.assertFalse(env.causal[1].counters["audible_barrier_attempts"])

    def test_observed_cat_and_blocked_lion_teach_a_witness(self):
        env = self.controlled()
        env.cat.health = 1.
        env.cat.position = DOOR_OUT
        env.cat.memory_shelter = True
        env.bodies[0].position = (4, 1)
        env.bodies[0].heading = 3
        env.step((REST, REST))
        self.assertEqual(env.cat.position, DOOR_IN)
        self.assertEqual(env.lion.position, DOOR_OUT)
        self.assertEqual(env.causal[0].refuge[DOOR_IN].witnessed, 1)
        self.assertFalse(env.causal[1].refuge)

    def test_no_evidence_for_unnoticed_block_or_sleeping_occupant(self):
        env = self.controlled()
        env.bodies[0].position = DOOR_IN
        env.bodies[0].heading = 1
        env.bodies[0].sleeping = True
        env.bodies[0].fatigue = .7
        env.step((REST, REST))
        self.assertEqual(env.lion.counters["blocked_passage_attempts"], 1)
        self.assertFalse(any(m.refuge for m in env.causal))

    def test_audible_contact_without_sequence_only_supplies_direction(self):
        env = self.controlled()
        env.cat.health = 1.
        env.cat.position = DOOR_IN
        env.cat_alert_until = env.ticks+10
        env.bodies[0].position = (0, 1)
        env.bodies[0].heading = 3
        env.step((REST, REST))
        self.assertEqual(env.lion.counters["blocked_passage_attempts"], 1)
        self.assertEqual(env.causal[0].counters["audible_barrier_attempts"], 1)
        self.assertFalse(env.causal[0].refuge)
        state = env.observe(0)
        view = env.planning_perception(0, state)
        self.assertEqual(view.barrier_sound_direction, 1)
        self.assertIsNone(view.threat_cell)

    def test_entering_without_threat_does_not_teach_safety(self):
        env = self.controlled()
        env.lion.health = 0.
        env.step((3, REST))
        self.assertEqual(env.bodies[0].position, DOOR_IN)
        self.assertFalse(env.causal[0].refuge)
        self.assertIn((DOOR_OUT, DOOR_IN), env.causal[0].passages)
        self.assertTrue(env.causal[0].walls)

    def test_failed_lion_attempts_are_not_endlessly_repeated(self):
        env = self.controlled()
        env.bodies[0].position = DOOR_IN
        env.bodies[0].heading = 1
        for _ in range(LION_RETRY_LIMIT):
            env.step((REST, REST))
        self.assertEqual(env.lion.counters["blocked_passage_attempts"], LION_RETRY_LIMIT)
        self.assertEqual(env.lion.counters["abandoned_blocked_passages"], 1)
        for _ in range(LION_PASSAGE_AVOID_TICKS-1):
            env.step((REST, REST))
        self.assertEqual(env.lion.counters["blocked_passage_attempts"], LION_RETRY_LIMIT)
        self.assertNotIn(env.lion.position, env.shelter)

    def test_silence_alone_cannot_confirm_refuge(self):
        evidence = RefugeEvidence(quiet_after_crossing=100)
        self.assertLess(evidence.confidence, EVIDENCE_THRESHOLD)
        evidence.direct_visual = 1
        self.assertGreaterEqual(evidence.confidence, EVIDENCE_THRESHOLD)
        evidence.contrary = 2
        self.assertLess(evidence.confidence, EVIDENCE_THRESHOLD)

    def test_real_attack_revises_previously_learned_hypothesis(self):
        env = self.controlled()
        cell = DOOR_OUT
        env.causal[0].refuge[cell] = RefugeEvidence(direct_visual=1)
        before = env.causal[0].refuge[cell].confidence
        env.step((REST, REST))
        self.assertEqual(env.fauna_contacts[0]["lion_attacks"], 1)
        self.assertEqual(env.causal[0].refuge[cell].contrary, 1)
        self.assertLess(env.causal[0].refuge[cell].confidence, before)

    def test_refuge_plan_uses_learned_cells_not_house_coordinates(self):
        env = self.controlled()
        bot = CausalLearner("test", 42)
        state = env.observe(0)
        view = env.planning_perception(0, state)
        origin, dest = (4, 4), (5, 4)
        view = replace(view, position=origin, needs=(.3,.3,.6), cells=frozenset((origin,dest)),
                       walls=0, places=(), refuges=((dest, .8),), learned_passages=(),
                       learned_obstacles=(), threat_cell=(3,4), fear=.8, elevated=False)
        session = CausalSession()
        session.perceive(view)
        choice = bot.refuge_choice(view, session, threat=view.threat_cell)
        self.assertEqual(choice[1:], (dest, (1,)))
        action = bot.select_refuge(view, session, choice)
        self.assertEqual(action, 1)
        after = replace(view, position=dest, tick=view.tick+1)
        session.transition(view, action, after)
        self.assertEqual(session.refuge_arrival_sites[dest], 1)
        self.assertIsNone(bot.refuge_choice(replace(view, refuges=()), session))

    def test_report_and_frozen_evaluation(self):
        env = self.controlled()
        env.learn_threat(0, "lion", DOOR_OUT, True)
        env.step((3, REST))
        report = env.contact_summary()
        self.assertEqual(report, json.loads(json.dumps(report, allow_nan=False)))
        bots = [CausalLearner("A", 42), CausalLearner("B", 43)]
        before = [b.snapshot() for b in bots]
        self.assertEqual(len(evaluate_pair(bots, episodes=1)), 2)
        self.assertEqual(before, [b.snapshot() for b in bots])

    def test_food_is_conserved_in_default_run(self):
        pair = BenchmarkPair(version=12)
        for _ in range(500):
            if not pair.tick():
                break
            env = pair.env
            self.assertEqual(env.food_remaining()+sum(c["food_eaten"] for c in env.contacts)
                             +env.animal_rations_eaten, env.initial_food)


if __name__ == "__main__":
    unittest.main()
