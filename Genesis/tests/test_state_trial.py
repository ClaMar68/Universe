import json
import unittest
from dataclasses import replace

from genesis.experiment import NUT, FOCUS
from genesis.fauna import WATER_CELL
from genesis.life_benchmark import BenchmarkPair, evaluate_pair
from genesis.state_trial import StateHabitat, StateLearner, object_cue
from genesis.water_trial import WaterHabitat, Vessel, CAPACITY_ML, SOURCE_ML


class ObjectStateTests(unittest.TestCase):
    def setUp(self):
        self.env = StateHabitat(123)
        self.env.cat.health = self.env.lion.health = 0.
        self.env.bodies[0].position = (2, 5)
        self.env.bodies[1].position = (8, 8)
        self.env.bodies[0].heading = 3
        self.shells = [o for o in self.env.objects.values() if isinstance(o, Vessel)]
        self.first, self.second, self.third = self.shells[:3]
        self.bot = StateLearner("Eva", 1)

    def fill(self, obj, amount=CAPACITY_ML):
        obj.change_water(self.env.take_source(amount))

    def view(self):
        state = self.env.observe(0)
        return state, self.env.planning_perception(0, state)

    def experience(self, action=5):
        state, before = self.view()
        self.env.step((action, 6))
        state, after = self.view()
        self.bot.record_experience(before, action, after, self.env.last_effects[0])
        return before, after

    def teach_drinking(self):
        self.first.cell = (2, 5)
        self.env.focus[0] = self.first.id
        self.env.bodies[0].thirst = .8
        self.fill(self.first)
        cue = object_cue(self.first)
        self.experience()
        self.assertEqual(self.first.water_ml, 0)
        self.assertGreater(self.bot.utility(cue, 5, (.3,.9,.3)), 0.)
        return cue

    def test_world_and_no_preinstalled_knowledge(self):
        previous = WaterHabitat(123)
        self.assertEqual(self.env.food, previous.food)
        self.assertEqual([o.snapshot() for o in self.env.objects.values()],
                         [o.snapshot() for o in previous.objects.values()])
        self.assertFalse(self.bot.skill_trials)
        self.assertIsInstance(BenchmarkPair(version=14).env, StateHabitat)
        state, view = self.view()
        self.bot.session.perceive(view)
        self.assertIsNone(self.bot.choose_goal(state, view, self.bot.session, False))

    def test_empty_and_filled_differ_in_q_features_and_utility(self):
        self.first.cell = (2, 5)
        self.env.focus[0] = self.first.id
        state_empty, _ = self.view()
        cue = self.teach_drinking()
        empty = object_cue(self.first)
        self.assertNotEqual(cue, empty)
        self.assertEqual(self.bot.utility(empty, 5, (.3,.9,.3)), 0.)
        self.fill(self.first)
        state_full, _ = self.view()
        self.assertNotEqual(self.bot.features(state_empty, 5), self.bot.features(state_full, 5))
        self.assertNotEqual(self.bot.outcome_key(state_empty, 5), self.bot.outcome_key(state_full, 5))

    def test_eva_regression_known_empty_not_target(self):
        self.teach_drinking()
        self.first.cell = (3, 0)
        self.second.cell = (2, 5)
        self.third.cell = (2, 5)
        self.fill(self.second, 420)
        self.fill(self.third, 444)
        self.env.bodies[0].position = (3, 5)
        self.env.bodies[0].heading = 3
        self.env.bodies[0].thirst = .99
        state, view = self.view()
        self.bot.session.perceive(view)
        self.bot.session.cells.update((3, y) for y in range(6))
        choice = self.bot.choose_goal(state, view, self.bot.session, False, (5,))
        self.assertIsNotNone(choice)
        _, goal, route = choice
        self.assertEqual(goal.cell, (2, 5))
        self.assertIn("liquid", goal.cue)
        self.assertEqual(len(route), 1)
        self.assertEqual(self.env.water_balance(), SOURCE_ML)

    def test_focus_on_correct_state_not_current_empty_shell(self):
        self.teach_drinking()
        self.second.cell = self.first.cell
        self.fill(self.second)
        self.env.focus[0] = self.first.id
        self.env.bodies[0].thirst = .9
        state, view = self.view()
        self.bot.session.perceive(view)
        _, goal, route = self.bot.choose_goal(state, view, self.bot.session, False, (5,))
        self.assertEqual(goal.mode, "state_focus")
        self.assertEqual(goal.action, FOCUS)
        self.assertFalse(route)
        self.assertIn("liquid", goal.cue)

    def test_source_drink_does_not_credit_an_unrelated_object(self):
        self.env.bodies[0].position = WATER_CELL
        self.env.bodies[0].thirst = .8
        self.env.focus[0] = self.first.id
        before, _ = self.experience()
        self.assertTrue(before.source_reachable)
        self.assertEqual(self.bot.skill_success["water", 5], 1)
        self.assertEqual(self.bot.skill_trials[before.selected_cue, 5], 0)
        self.assertEqual(self.bot.skill_trials[before.surface_cue, 5], 0)

    def test_satisfied_need_not_recorded_as_failed_drinking(self):
        self.env.bodies[0].position = WATER_CELL
        self.env.bodies[0].thirst = .8
        self.experience()
        before = self.bot.skill_trials["water", 5]
        for _ in range(5):
            self.env.bodies[0].thirst = .01
            self.experience()
        self.assertEqual(self.bot.skill_trials["water", 5], before)
        self.assertEqual(self.bot.state_credit["low_need_trials_not_rated"], 5)

    def test_high_object_not_direct_goal_when_grounded(self):
        state, view = self.view()
        cue = "object:5:intact:high:present"
        self.bot.skill_trials[cue, 4] = 1
        self.bot.skill_success[cue, 4] = 1
        self.bot.skill_relief[cue, 4] = (.34, 0., 0.)
        view = replace(view, needs=(.9,.2,.2), sites=((view.position, cue),),
                       local_objects=((999, cue),), selected_cue=cue)
        self.bot.session.perceive(view)
        self.assertIsNone(self.bot.choose_goal(state, view, self.bot.session, False))

    def test_hidden_changes_not_known_until_seen(self):
        self.first.cell = (2, 5)
        self.fill(self.first)
        self.view()
        old = self.env.object_states[0][self.first.id]
        self.env.bodies[0].position = (8, 8)
        self.env.bodies[0].heading = 1
        self.env.water_totals["spilled_ml"] += self.first.water_ml
        self.first.change_water(-self.first.water_ml)
        self.view()
        self.assertEqual(self.env.object_states[0][self.first.id], old)
        self.env.bodies[0].position = (2, 5)
        self.env.bodies[0].heading = 3
        self.view()
        self.assertIn("empty", self.env.object_states[0][self.first.id].cue)
        self.assertGreater(self.env.state_counters[0]["observed_state_changes"],0)

    def test_nut_closed_and_open(self):
        nut = next(o for o in self.env.objects.values() if o.kind == NUT)
        self.assertIn("sealed", object_cue(nut))
        self.env._impact(0, 18, nut, nut.fracture_energy+1)
        self.assertIn("broken", object_cue(nut))
        self.assertIn("present", object_cue(nut))

    def test_frozen_evaluation_and_report(self):
        p = BenchmarkPair(version=14)
        for _ in range(250):
            if not p.tick():
                break
            self.assertEqual(p.env.water_balance(), SOURCE_ML)
            self.assertEqual(p.env.food_remaining()+sum(c["food_eaten"] for c in p.env.contacts)
                             +p.env.animal_rations_eaten, 50)
        report = p.env.contact_summary()
        self.assertEqual(report, json.loads(json.dumps(report, allow_nan=False)))
        bots = [s.bot for s in p.subjects]
        before = [bot.snapshot() for bot in bots]
        result = evaluate_pair(bots, episodes=1)
        self.assertEqual([bot.snapshot() for bot in bots], before)
        self.assertEqual(len(result), 2)


if __name__ == "__main__":
    unittest.main()
