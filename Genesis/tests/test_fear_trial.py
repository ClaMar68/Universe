import unittest

from genesis.fauna import MEAT
from genesis.fear_trial import (
    FearHabitat, FearLearner, THREAT_MEMORY_TICKS, DIRECT_ASSOCIATION, WITNESSED_ASSOCIATION,
    distance, flight_threshold,
)
from genesis.learning import TURN_LEFT, TURN_RIGHT
from genesis.life_benchmark import BenchmarkPair, evaluate_pair
from genesis.planning import Session, neighbor
from genesis.rest_trial import RestHabitat, REST


class FearTests(unittest.TestCase):
    def controlled(self):
        env = FearHabitat(123)
        env.cat.health = 0.
        env.bodies[0].position, env.bodies[1].position = (4, 4), (8, 8)
        env.bodies[0].heading = 1
        env.lion.position = (5, 4)
        env.lion.hunger = .8
        for obj in env.objects.values():
            if obj.kind == MEAT:
                obj.portions = 0
        return env

    def view(self, env, index=0):
        state = env.observe(index)
        return state, env.planning_perception(index, state)

    def test_world_and_unlearned_behavior_are_unchanged(self):
        old = BenchmarkPair(version=9)
        new = BenchmarkPair(version=10)
        self.assertIsInstance(new.env, FearHabitat)
        self.assertIsInstance(new.subjects[0].bot, FearLearner)
        self.assertEqual(old.env.food, new.env.food)
        self.assertEqual(old.env.water, new.env.water)
        self.assertEqual([o.snapshot() for o in old.env.objects.values()],
                         [o.snapshot() for o in new.env.objects.values()])
        self.assertEqual([a.snapshot() for a in old.env.animals],
                         [a.snapshot() for a in new.env.animals])
        for _ in range(250):
            self.assertTrue(old.tick())
            self.assertTrue(new.tick())
            self.assertEqual(old.last_actions, new.last_actions)
            self.assertEqual([b.position for b in old.env.bodies], [b.position for b in new.env.bodies])
        self.assertFalse(any(m.associations for m in new.env.fear_memory))

    def test_sight_of_unknown_lion_does_not_create_fear(self):
        env = self.controlled()
        state, view = self.view(env)
        self.assertNotEqual(state[35], 4)
        self.assertEqual(view.fear, 0.)
        self.assertIsNone(view.threat_cell)

    def test_real_attack_teaches_victim_not_distant_peer(self):
        env = self.controlled()
        env.lion.position = env.bodies[0].position
        env.step((REST, REST))
        self.assertEqual(env.fauna_contacts[0]["lion_attacks"], 1)
        self.assertTrue(env.bodies[0].alive)
        self.assertEqual(env.fear_memory[0].associations, {"lion": DIRECT_ASSOCIATION})
        self.assertFalse(env.fear_memory[1].associations)
        self.assertGreaterEqual(env.fear_memory[0].level, .9)
        bot = FearLearner("test", 42)
        state, view = self.view(env)
        origin = env.bodies[0].position
        action = bot.planning_action(state, view)
        self.assertIn(action, range(4))
        self.assertEqual(bot.session.last_decision_mode, "flight")
        env.step((action, REST))
        self.assertGreater(distance(env.bodies[0].position, origin), 0.)
        self.assertGreaterEqual(env.fear_memory[0].counters["high_fear_away_steps"], 1)

    def test_witnessing_requires_sight_not_global_event(self):
        env = self.controlled()
        env.bodies[1].position = (4, 6)
        env.bodies[1].heading = 0
        env.lion.position = env.bodies[0].position
        env.step((REST, REST))
        self.assertEqual(env.fear_memory[0].associations["lion"], DIRECT_ASSOCIATION)
        self.assertEqual(env.fear_memory[1].associations["lion"], WITNESSED_ASSOCIATION)
        self.assertEqual(env.fear_memory[1].counters["witnessed_experiences"], 1)
        env = self.controlled()
        env.bodies[1].position = (4, 6)
        env.bodies[1].heading = 2
        env.lion.position = env.bodies[0].position
        env.step((REST, REST))
        self.assertEqual(env.fear_memory[0].associations["lion"], DIRECT_ASSOCIATION)
        self.assertFalse(env.fear_memory[1].associations)

    def test_fear_decays_and_hidden_position_is_not_known(self):
        env = self.controlled()
        env.learn_threat(0, "lion", (5, 4), True)
        _, view = self.view(env)
        self.assertEqual(view.threat_cell, (5, 4))
        self.assertGreaterEqual(view.fear, .9)
        env.bodies[0].heading = 3
        env.lion.position = (8, 8)
        env.lion.behavior = "resting"
        for tick in range(1, THREAT_MEMORY_TICKS+1):
            env.ticks = tick
            _, view = self.view(env)
            self.assertEqual(view.threat_source, "memory")
            self.assertEqual(view.threat_cell, (5, 4))
        env.ticks = THREAT_MEMORY_TICKS+5
        _, view = self.view(env)
        self.assertEqual(view.fear, 0.)
        self.assertIsNone(view.threat_cell)
        self.assertEqual(env.fear_memory[0].associations["lion"], DIRECT_ASSOCIATION)
        env.lion.position = (3, 4)
        env.ticks += 1
        _, view = self.view(env)
        self.assertEqual(view.threat_cell, (3, 4))
        self.assertGreaterEqual(view.fear, flight_threshold(.5))

    def test_sound_is_approximate_and_does_not_reveal_hidden_exact_cell(self):
        env = self.controlled()
        b = env.bodies[0]
        b.heading = 3
        env.lion.position = (6, 5)
        env.lion.behavior = "hunting"
        env.learn_threat(0, "lion", (4, 4), True)
        env.ticks += 1
        _, view = self.view(env)
        self.assertEqual(view.threat_source, "sound")
        self.assertEqual(view.threat_cell, (6, 4))
        self.assertNotEqual(view.threat_cell, env.lion.position)

    def test_flight_respects_walls_and_has_no_shelter_target(self):
        env = self.controlled()
        env.bodies[0].position = (0, 0)
        env.bodies[0].heading = 1
        env.learn_threat(0, "lion", (1, 0), True)
        state, view = self.view(env)
        session = Session()
        bot = FearLearner("test", 42)
        action = bot.planning_action(state, view, session=session)
        self.assertEqual(action, 2)
        self.assertGreater(distance(neighbor(view.position, action), view.threat_cell),
                           distance(view.position, view.threat_cell))
        self.assertIsNone(session.goal)
        self.assertEqual(session.route, ())
        session.temporary_blocks[(view.position, (0, 1))] = view.tick+5
        action = bot.planning_action(state, view, session=session)
        self.assertIn(action, (TURN_LEFT, TURN_RIGHT))
        self.assertEqual(session.last_decision_mode, "fear_scan")

    def test_exhausted_sleep_still_takes_precedence(self):
        env = self.controlled()
        env.learn_threat(0, "lion", env.lion.position, True)
        env.bodies[0].fatigue = 1.
        self.assertEqual(env.required_action(0), REST)
        self.assertNotEqual(env.fear_memory[0].level, 0.)

    def test_frozen_evaluation_keeps_weights_unchanged(self):
        pair = BenchmarkPair(version=10)
        bots = [s.bot for s in pair.subjects]
        initial = [b.snapshot() for b in bots]
        evaluation = evaluate_pair(bots, episodes=1)
        self.assertEqual(initial, [b.snapshot() for b in bots])
        self.assertTrue(all("flight_decisions" in x["experiment_totals"] for x in evaluation))


if __name__ == "__main__":
    unittest.main()
