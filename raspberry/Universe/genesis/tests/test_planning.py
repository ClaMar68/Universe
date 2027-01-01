import unittest
from dataclasses import replace
from random import Random

from genesis.learning import Drives
from genesis.planning import (
    PlanningHabitat, PlanningLearner, Perception, Goal, Session,
)
from genesis.life_benchmark import BenchmarkPair, evaluate_pair
from genesis.fauna import WATER_CELL, SHELTER


class PlanningTests(unittest.TestCase):
    def controlled(self):
        env = PlanningHabitat(123)
        env.food.clear()
        env.objects.clear()
        env.bodies[0].position, env.bodies[1].position = (3, 4), (7, 7)
        env.bodies[0].heading = 1
        env.cat.position, env.lion.position = (8, 8), (8, 7)
        return env

    def test_perception_does_not_expose_unseen_water_or_peer_memory(self):
        env = self.controlled()
        env.bodies[0].position, env.bodies[0].heading = (0, 0), 0
        env.bodies[1].position, env.bodies[1].heading = (3, 4), 1
        env.observe(1)
        view = env.planning_perception(0, env.observe(0))
        self.assertNotIn((WATER_CELL, "water"), view.sites)
        self.assertNotIn(WATER_CELL, view.cells)
        self.assertIn(WATER_CELL, env.bodies[1].memory.water)
        self.assertNotIn(WATER_CELL, env.bodies[0].memory.water)

    def test_no_pretrained_action_effects_or_learned_goals(self):
        env = self.controlled()
        bot = PlanningLearner("a", 9)
        state = env.observe(0)
        view = env.planning_perception(0, state)
        bot.session.perceive(view)
        self.assertFalse(bot.skill_trials)
        self.assertEqual(bot.utility("water", 5, view.needs), 0.)
        self.assertIsNone(bot.choose_goal(state, view, bot.session, False))
        self.assertEqual(bot.choose_goal(state, view, bot.session, True)[1].mode, "probe")

    def test_learned_water_action_and_route_from_perceived_cells(self):
        env = self.controlled()
        bot = PlanningLearner("a", 17)
        env.bodies[0].thirst = .9
        state = env.observe(0)
        before = env.planning_perception(0, state)
        env.step((5, 6))
        after = env.planning_perception(0, env.observe(0))
        bot.record_experience(before, 5, after)
        self.assertGreater(bot.utility("water", 5, (.3, .9, .1)), 0.)
        self.assertEqual(bot.utility("local", 5, (.3, .9, .1)), 0.)
        env.bodies[0].position, env.bodies[0].heading = (1, 4), 1
        env.bodies[0].thirst = .9
        state = env.observe(0)
        view = env.planning_perception(0, state)
        bot.session.perceive(view)
        _, goal, route = bot.choose_goal(state, view, bot.session, False)
        self.assertEqual(goal, Goal(WATER_CELL, "water", 5, "learned"))
        self.assertGreater(len(route), 1)
        self.assertEqual(route[0], 1)
        for action in route:
            self.assertIn(action, range(4))

    def test_effect_association_is_generic_not_hardwired(self):
        env = self.controlled()
        bot = PlanningLearner("a", 18)
        state = env.observe(0)
        before = env.planning_perception(0, state)
        before = replace(before, needs=(.2, .9, .2))
        after = replace(before, needs=(.2, .3, .2), tick=before.tick+1)
        bot.record_experience(before, 14, after)
        bot.session.perceive(before)
        _, goal, _ = bot.choose_goal(state, before, bot.session, False)
        self.assertEqual(goal.action, 14)
        self.assertEqual(bot.utility("water", 5, before.needs), 0.)

    def test_graph_uses_only_known_cells_and_local_walls(self):
        view = Perception((0, 0), (.3,.9,.2), ("local",),
                          frozenset({(0,0),(1,0),(0,1),(1,1)}),
                          (), (), 1 << 1, False, 0)
        session = Session()
        session.perceive(view)
        paths = session.paths(view)
        self.assertEqual(paths[(1,0)][1], (2,1,0))
        self.assertNotIn((2,0), paths)
        self.assertIn(((0,0),(1,0)), session.walls)

    def test_failed_movement_replans_and_recovers(self):
        view = Perception((0,0), (.2,.9,.2), ("local",),
                          frozenset({(0,0),(1,0),(0,1),(1,1)}),
                          (), (), 0, False, 0)
        session = Session()
        session.perceive(view)
        goal = Goal((1,0), "water", 5, "learned")
        session.goal, session.route, session.planned_action = goal, (1,), 1
        after = replace(view, tick=1)
        session.transition(view, 1, after)
        self.assertIsNone(session.goal)
        self.assertEqual(session.stats["replans"], 1)
        self.assertIn(((0,0),(1,0)), session.temporary_blocks)
        self.assertEqual(session.paths(after)[(1,0)][1], (2,1,0))
        session.perceive(replace(after, tick=7))
        self.assertEqual(session.paths(after)[(1,0)][1], (1,))

    def test_failed_learned_action_lowers_expected_utility(self):
        env = self.controlled()
        bot = PlanningLearner("a", 20)
        view = env.planning_perception(0, env.observe(0))
        before = replace(view, needs=(.1,.9,.1))
        success = replace(before, needs=(.1,.45,.1))
        bot.record_experience(before, 5, success)
        original = bot.utility("water", 5, before.needs)
        for _ in range(3):
            bot.record_experience(before, 5, before)
        self.assertLess(bot.utility("water", 5, before.needs), original)
        self.assertGreater(bot.utility("water", 5, before.needs), 0.)

    def test_goals_never_override_zero_survival_drive(self):
        env = self.controlled()
        bot = PlanningLearner("a", 21, Drives(survival=0., curiosity=0.))
        state = env.observe(0)
        view = env.planning_perception(0, state)
        for i in range(30):
            bot.planning_action(state, view, rng=Random(i))
        self.assertEqual(bot.session.stats["planned_decisions"], 0)

    def test_live_conservation_and_evaluation_frozen(self):
        pair = BenchmarkPair(shelter_food=False)
        for _ in range(1250):
            if not pair.tick():
                break
        env = pair.env
        bots = [subject.bot for subject in pair.subjects]
        self.assertEqual(env.food_remaining()+sum(c["food_eaten"] for c in env.contacts)+env.animal_rations_eaten, 50)
        self.assertEqual(env.water, {WATER_CELL})
        self.assertNotIn(env.lion.position, SHELTER)
        self.assertTrue(all(b.session.stats["planned_moves"] > 0 for b in bots))
        self.assertTrue(all(b.session.stats["goals_with_relief"] > 0 for b in bots))
        self.assertTrue(all(b.skill_success["water",5] > 0 for b in bots))
        self.assertIsNot(bots[0].session, bots[1].session)
        self.assertIsNot(bots[0].skill_relief, bots[1].skill_relief)
        snapshots = [b.snapshot() for b in bots]
        self.assertTrue(all(s["schema"] == "genesis-feature-q-v8-planning" for s in snapshots))
        evaluate_pair(bots, episodes=1, shelter_food=False)
        self.assertEqual([b.snapshot() for b in bots], snapshots)


if __name__ == "__main__":
    unittest.main()
