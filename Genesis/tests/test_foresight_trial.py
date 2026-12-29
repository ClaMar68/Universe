import json
import unittest
from dataclasses import replace
from random import Random

from genesis.foresight_trial import ForesightHabitat, ForesightLearner, REGROWTH_TICKS
from genesis.life_benchmark import BenchmarkPair, evaluate_pair
from genesis.community_trial import GATHER
from genesis.experiment import DROP
from genesis.fauna import WATER_CELL, MEAT
from genesis.water_trial import SOURCE_ML
from genesis.learning import TURN_LEFT


class ForesightTests(unittest.TestCase):
    def setUp(self):
        self.env = ForesightHabitat(123)
        self.env.cat.health = self.env.lion.health = 0.
        self.env.bodies[0].position = (4,4)
        self.env.bodies[1].position = (8,8)
        self.bot = ForesightLearner("Adam",123)

    def view(self, i=0):
        s = self.env.observe(i)
        return s, self.env.planning_perception(i,s)

    def test_food_growth_preserves_collected_stock_and_capacity(self):
        env = self.env
        a,b = list(env.natural_capacity)[:2]
        body = env.bodies[0]
        body.position = a
        env.apply_object_action(0,GATHER)
        self.assertEqual(env.natural_food[a],3)
        body.position = b
        env.apply_object_action(0,DROP)
        self.assertEqual(env.food[b],5)
        self.assertEqual(env.natural_food[b],4)
        body.position = a
        self.assertTrue(env.food_regrowth_stats()["conserved"])
        env.ticks = REGROWTH_TICKS-1
        env.regrow_food()
        self.assertEqual(env.natural_food[a],3)
        env.ticks += 1
        env.regrow_food()
        self.assertEqual(env.food[a],4)
        self.assertEqual(env.food[b],5)
        self.assertEqual(env.regrown_food,1)
        env.regrow_food()
        self.assertEqual(env.regrown_food,1)
        env.ticks += REGROWTH_TICKS
        env.regrow_food()
        self.assertEqual(env.food[b],5)
        self.assertEqual(env.regrowth_cycles,2)
        self.assertTrue(env.food_regrowth_stats()["conserved"])

    def test_deposit_on_new_site_never_regrows(self):
        env = self.env
        a = next(iter(env.natural_capacity))
        env.bodies[0].position = a
        env.apply_object_action(0,GATHER)
        dest = next((x,8) for x in range(9) if (x,8) not in env.natural_capacity)
        env.bodies[0].position = dest
        env.apply_object_action(0,DROP)
        self.assertEqual(env.food[dest],1)
        env.ticks = REGROWTH_TICKS
        env.regrow_food()
        self.assertEqual(env.food[dest],1)
        self.assertTrue(env.food_regrowth_stats()["conserved"])

    def test_actual_eating_from_growth_site(self):
        env = self.env
        cell = next(iter(env.natural_capacity))
        env.bodies[0].position = cell
        env.bodies[0].hunger = .8
        env.step((4,6))
        self.assertEqual(env.natural_food[cell],3)
        self.assertTrue(env.food_regrowth_stats()["conserved"])

    def test_no_calendar_or_natural_sites_in_perception(self):
        _,v = self.view()
        for attr in ("natural_capacity","natural_food","regrowth_log","regrowth_cycles","regrown_food"):
            self.assertFalse(hasattr(v,attr))

    def test_sound_from_actual_movement_wakes_only_nearby_sleeper(self):
        env = self.env
        a,b = env.bodies
        a.sleeping = b.sleeping = True
        env.lion.health = 1.
        env.lion.position = (4,2)
        env.move_animal(env.lion,(4,2))
        self.assertTrue(a.sleeping)
        env.move_animal(env.lion,(4,3))
        self.assertFalse(a.sleeping)
        self.assertTrue(b.sleeping)
        self.assertEqual(a.position,(4,4))
        self.assertTrue(env.wake_guard[0])
        _,v = self.view()
        self.assertTrue(v.heard_sound)
        self.assertEqual(v.sound_direction,0)
        self.assertFalse(env.fear_memory[0].associations)

    def test_wall_attenuates_actual_sound(self):
        env = self.env
        a = env.bodies[0]
        a.position = (1,0)
        a.sleeping = True
        env.emit_sound((2,0),1.)
        self.assertTrue(a.sleeping)

    def test_completed_sleep_is_personal_experience(self):
        env = self.env
        a = env.bodies[0]
        a.fatigue = .75
        env.step((6,6))
        self.assertTrue(a.sleeping)
        a.fatigue = .201
        env.step((6,6))
        self.assertFalse(a.sleeping)
        self.assertEqual(env.sleep_evidence[0][a.position].completed,1)
        self.assertFalse(env.sleep_evidence[1])
        self.assertEqual(env.foresight_counters[0]["sleep_completed"],1)

    def test_prediction_learned_from_actual_body_transitions(self):
        env = self.env
        self.assertEqual(self.bot.forecast((.3,.3,.3)),(.3,.3,.3))
        for _ in range(10):
            _,before = self.view()
            env.step((TURN_LEFT,6))
            _,after = self.view()
            self.bot.record_experience(before,TURN_LEFT,after,env.last_effects[0])
        self.assertTrue(all(x >= 6 for x in self.bot.rate_samples))
        projected = self.bot.forecast((.3,.3,.3))
        self.assertTrue(all(x > .3 for x in projected))
        self.assertGreater(projected[2],projected[0])

    def test_sleep_choice_uses_private_experience_not_fixed_shelter(self):
        env = self.env
        _,v = self.view()
        origin = v.position
        alternate = (4,5)
        self.bot.rate_samples[2] = 10
        self.bot.rates[2] = .005
        v = replace(v,needs=(.2,.2,.65),cells=frozenset((origin,alternate)),walls=0,
                    sites=(),places=(),sleep_sites=(),dangers=())
        session = self.bot.session
        session.perceive(v)
        future = self.bot.forecast(v.needs)
        self.assertIsNone(self.bot.sleep_choice(v,session,future,False))
        v = replace(v,sleep_sites=((origin,0,2,0,0,12),(alternate,1,0,0,0,50)))
        goal,route = self.bot.sleep_choice(v,session,future,False)
        self.assertEqual(goal.cell,alternate)
        self.assertEqual(len(route),1)

    def test_sound_does_not_cancel_an_actual_attack(self):
        env = self.env
        a = env.bodies[0]
        a.fatigue = .75
        env.lion.health = 1.
        env.lion.position = (4,3)
        env.lion.hunger = .8
        env.lion.thirst = .1
        env.lion.fatigue = .1
        for obj in env.objects.values():
            if obj.kind == MEAT:
                obj.cell = (8,8)
        env.step((6,6))
        self.assertEqual(env.foresight_counters[0]["sound_wakings"],1)
        self.assertEqual(env.fauna_contacts[0]["lion_attacks"],1)
        self.assertEqual(env.sleep_evidence[0][a.position].attacked,1)
        self.assertEqual(env.sleep_evidence[0][a.position].sound,0)
        self.assertFalse(a.sleeping)

    def test_forecast_uses_learned_drinking_effect_before_high_thirst(self):
        env = self.env
        a = env.bodies[0]
        a.position = WATER_CELL
        a.thirst = .8
        _,before = self.view()
        env.step((5,6))
        _,after = self.view()
        self.bot.record_experience(before,5,after,env.last_effects[0])
        for _ in range(10):
            _,before = self.view()
            env.step((TURN_LEFT,6))
            _,after = self.view()
            self.bot.record_experience(before,TURN_LEFT,after,env.last_effects[0])
        a.thirst,a.hunger,a.fatigue = .61,.2,.2
        state,v = self.view()
        self.assertGreater(self.bot.forecast(v.needs)[1],.65)
        self.assertLess(v.needs[1],.65)
        action = self.bot.planning_action(state,v,rng=Random(1))
        self.assertEqual(action,5)
        self.assertEqual(self.bot.session.last_decision_mode,"forecast_water")

    def test_regrowth_occurs_in_world_step_at_exact_day_boundary(self):
        env = self.env
        cell = next(iter(env.natural_capacity))
        a = env.bodies[0]
        a.position = cell
        a.hunger = .8
        env.ticks = REGROWTH_TICKS-2
        env.step((4,6))
        self.assertEqual(env.food[cell],3)
        env.step((6,6))
        self.assertEqual(env.food[cell],4)
        self.assertEqual(env.regrowth_log,[{"tick":REGROWTH_TICKS,"portions":1}])
        self.assertTrue(env.food_regrowth_stats()["conserved"])

    def test_frozen_evaluation_and_report(self):
        p = BenchmarkPair(version=15)
        self.assertIsInstance(p.env,ForesightHabitat)
        for _ in range(250):
            if not p.tick():
                break
            self.assertTrue(p.env.food_regrowth_stats()["conserved"])
            self.assertEqual(p.env.water_balance(),SOURCE_ML)
        report = p.env.contact_summary()
        self.assertEqual(report,json.loads(json.dumps(report,allow_nan=False)))
        bots = [s.bot for s in p.subjects]
        before = [bot.snapshot() for bot in bots]
        self.assertEqual(len(evaluate_pair(bots,episodes=1)),2)
        self.assertEqual([bot.snapshot() for bot in bots],before)


if __name__ == "__main__":
    unittest.main()
