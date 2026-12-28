import unittest
import json
from dataclasses import replace
from random import Random

from genesis.community_trial import CommunityHabitat, CommunityLearner, CommunitySession, GATHER, ALARM
from genesis.experiment import DROP, TAKE, THROW
from genesis.fear_trial import FearHabitat
from genesis.life_benchmark import BenchmarkPair, evaluate_pair
from genesis.rest_trial import REST


class CommunityTests(unittest.TestCase):
    def controlled(self):
        env = CommunityHabitat(10000)
        env.cat.health = env.lion.health = 0.
        env.bodies[0].position, env.bodies[1].position = (2, 1), (8, 8)
        return env

    def test_world_and_no_preinstalled_knowledge(self):
        old = FearHabitat(10000)
        env = CommunityHabitat(10000)
        self.assertEqual(env.food, old.food)
        self.assertEqual(env.food_remaining(), old.food_remaining())
        self.assertEqual(env.shelter_stock(), 4)
        self.assertEqual(len(env.objects), len(old.objects)+2)
        self.assertTrue(all(not m.places and not m.piles for m in env.community))
        self.assertFalse(any(m.associations for m in env.fear_memory))
        self.assertIsInstance(BenchmarkPair(version=11).env, CommunityHabitat)

    def test_collect_move_drop_and_shared_eating(self):
        env = self.controlled()
        env.food[(2, 1)] = 2
        total = env.food_remaining()
        env.step((GATHER, REST))
        self.assertEqual(env.food[(2, 1)], 1)
        self.assertEqual(env.held(0).portions, 1)
        self.assertEqual(env.food_remaining(), total)
        env.step((GATHER, REST))
        self.assertEqual(env.food[(2, 1)], 1)
        env.step((3, REST))
        env.step((3, REST))
        self.assertEqual(env.bodies[0].position, (0, 1))
        env.step((DROP, REST))
        self.assertEqual(env.food[(0, 1)], 5)
        self.assertEqual(env.shelter_stock(), 5)
        self.assertEqual(env.peak_shelter_stock, 5)
        self.assertEqual(env.community[0].counters["food_portions_deposited_in_shelter"], 1)
        self.assertEqual(env.food_remaining(), total)
        env.bodies[0].position, env.bodies[1].position = (1, 1), (0, 1)
        env.step((REST, 4))
        self.assertEqual(env.food[(0, 1)], 4)
        self.assertEqual(env.food_remaining(), total-1)

    def test_throw_and_death_return_carried_food(self):
        env = self.controlled()
        env.food[(2, 1)] = 2
        total = env.food_remaining()
        env.step((GATHER, REST))
        env.bodies[0].heading = 3
        env.step((THROW, REST))
        self.assertEqual(env.food[(1, 1)], 1)
        self.assertEqual(env.food_remaining(), total)
        env.step((GATHER, REST))
        env.bodies[0].thirst = 1.
        env.bodies[0].health = .00001
        env.step((REST, REST))
        self.assertFalse(env.bodies[0].alive)
        self.assertIsNone(env.held(0))
        self.assertEqual(env.food[(2, 1)], 1)
        self.assertEqual(env.food_remaining(), total)

    def test_object_food_preserves_kind_and_portions(self):
        env = self.controlled()
        obj = next(o for o in env.objects.values() if o.sealed)
        env.bodies[0].position = obj.cell
        env.focus[0] = obj.id
        total = env.food_remaining()
        env.step((TAKE, REST))
        self.assertEqual(env.held(0), obj)
        action = next(a for a in range(4) if env.neighbor(obj.cell, a) != obj.cell
                      and env.neighbor(obj.cell, a) != env.bodies[1].position)
        env.step((action, REST))
        env.step((DROP, REST))
        self.assertTrue(obj.sealed)
        self.assertEqual(obj.portions, 1)
        self.assertEqual(env.food_remaining(), total)
        self.assertEqual(env.community[0].counters["food_portions_deposited"], 1)

    def test_alarm_local_no_hidden_threat_information(self):
        env = self.controlled()
        env.bodies[0].position, env.bodies[1].position = (4, 4), (5, 4)
        env.learn_threat(0, "lion", (4, 4), True)
        env.step((ALARM, REST))
        self.assertEqual(env.community[0].counters["alarm_calls"], 1)
        self.assertEqual(env.community[1].counters["alarms_heard"], 1)
        self.assertFalse(env.fear_memory[1].associations)
        self.assertIsNone(env.fear_memory[1].threat_cell)
        self.assertEqual(env.community[1].alarm_direction, 3)
        env.bodies[1].position = (8, 8)
        env.bodies[0].position = (0, 0)
        env.ticks += 20
        env.learn_threat(0, "lion", (0, 1), True)
        env.step((ALARM, REST))
        self.assertEqual(env.community[0].counters["alarm_calls"], 2)
        self.assertEqual(env.community[1].counters["alarms_heard"], 1)

    def test_only_direct_or_perceived_attack_places_learned(self):
        env = self.controlled()
        env.learn_threat(0, "lion", (2, 1), True)
        self.assertEqual(env.community[0].places[(2, 1)].attacks, 2.)
        self.assertFalse(env.community[1].places)

    def test_storage_target_chosen_from_experience_not_shelter_coordinates(self):
        env = self.controlled()
        bot = CommunityLearner("test", 42)
        state = env.observe(0)
        view = env.planning_perception(0, state)
        origin, dest = (2, 1), (3, 1)
        view = replace(view, position=origin, needs=(.3,.3,.3), cells=frozenset((origin,dest)),
                       walls=0, places=((dest, .9, 0., 4, 0),),
                       piles=((origin, 1, 0), (dest, 2, 0)), carrying_food=1, carrying_loose=True,
                       carrying_from=origin)
        session = CommunitySession()
        session.perceive(view)
        goal, route = bot.storage_goal(view, session)
        self.assertEqual(goal.cell, dest)
        self.assertEqual(route, (1,))
        self.assertIsNone(bot.storage_goal(replace(view, needs=(.95,.3,.3)), session))

    def test_storage_requires_action_experience_and_report_roundtrips(self):
        env = self.controlled()
        bot = CommunityLearner("test", 42)
        state = env.observe(0)
        view = replace(env.planning_perception(0, state), loose_eaten=1)
        self.assertFalse(bot.knows_storage_actions(state, view))
        bot.experiences[(GATHER, 0, 0, 0, 0, 0, "food_collected")] = 1
        self.assertFalse(bot.knows_storage_actions(state, view))
        bot.experiences[(DROP, 0, 0, 0, 9, 0, "released")] = 1
        self.assertTrue(bot.knows_storage_actions(state, view))
        env.community[0].place((2, 1)).attacks = 2.
        env.food[(2, 1)] = 2
        env.step((GATHER, REST))
        result = env.contact_summary()
        self.assertEqual(result, json.loads(json.dumps(result, allow_nan=False)))

    def test_frozen_evaluation_does_not_change_bot(self):
        bots = [CommunityLearner("Adam", 42), CommunityLearner("Eva", 43)]
        before = [b.snapshot() for b in bots]
        evaluation = evaluate_pair(bots, episodes=1)
        self.assertEqual(before, [b.snapshot() for b in bots])
        self.assertEqual(len(evaluation), 2)

    def test_seed_conserves_food_every_tick_and_autonomously_deposits(self):
        pair = BenchmarkPair(version=11)
        for _ in range(500):
            if not pair.tick():
                break
            env = pair.env
            self.assertEqual(env.food_remaining()+sum(c["food_eaten"] for c in env.contacts)
                             +env.animal_rations_eaten, env.initial_food)
        self.assertGreater(sum(m.counters["food_portions_deposited"] for m in pair.env.community), 0)


if __name__ == "__main__":
    unittest.main()
