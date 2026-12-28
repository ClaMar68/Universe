import unittest
from genesis.experiment import (
    ExperimentHabitat, ExperimentLearner, EXPERIMENT_ACTIONS, ROCK, STICK, NUT, TREE, FRUIT,
    FOCUS, INSPECT, TAKE, DROP, PUSH, STRIKE, THROW, CLIMB, DESCEND, TREE_HEIGHT,
)
from genesis.learning import Drives
from genesis.life_benchmark import BenchmarkPair, evaluate_pair


class ExperimentTests(unittest.TestCase):
    def controlled(self):
        env = ExperimentHabitat(123)
        env.food.clear()
        env.water = {(4, 4), (5, 4)}
        env.objects.clear()
        env.bodies[0].position, env.bodies[1].position = (4, 4), (5, 4)
        env.bodies[0].heading, env.bodies[1].heading = 1, 3
        return env

    def test_food_is_finite_and_counts_hidden_portions(self):
        env = ExperimentHabitat(10)
        self.assertEqual(env.food_remaining(), 126)
        self.assertEqual(len(env.objects), 66)
        self.assertEqual(env.contact_summary()["food_breakdown"], {
            "loose_portions": 84, "sealed_portions": 24, "attached_portions": 18,
            "other_object_portions": 0,
        })

    def test_shell_blocks_food_and_weak_impact(self):
        env = self.controlled()
        nut = env.add(NUT, (4, 4), .055, .65, fracture_energy=4., sealed=True, portions=1)
        stone = env.add(ROCK, (4, 4), .8, .93)
        env.step((4, 6))
        self.assertEqual(nut.portions, 1)
        env.step((STRIKE, 6))
        self.assertTrue(nut.sealed)
        env.step((FOCUS, 6))
        self.assertEqual(env.focus[0], stone.id)
        env.step((TAKE, 6))
        self.assertEqual(env.hands[0], stone.id)
        env.step((STRIKE, 6))
        self.assertFalse(nut.sealed)
        self.assertTrue(nut.fractured)
        self.assertEqual(env.food_remaining(), 1)
        self.assertEqual(env.experiments[0]["nuts_opened_with_held_object"], 1)
        env.step((DROP, 6))
        env.step((4, 6))
        self.assertEqual(env.food_remaining(), 0)
        self.assertEqual(env.experiments[0]["nut_eaten"], 1)
        self.assertEqual(env.contacts[0]["food_eaten"], 1)
        for _ in range(20):
            env.step((6, 6))
        self.assertEqual(env.food_remaining(), 0)

    def test_tree_fruit_requires_height_or_detachment(self):
        env = self.controlled()
        tree = env.add(TREE, (4, 4), 35., .60, portable=False, climbable=True)
        fruit = env.add(FRUIT, (4, 4), .45, .15, portions=3, height=TREE_HEIGHT,
                        parent=tree.id, attachment_energy=1.2)
        env.step((FOCUS, 6))
        self.assertEqual(env.focus[0], fruit.id)
        env.step((4, 6))
        env.step((TAKE, 6))
        self.assertEqual(fruit.portions, 3)
        self.assertIsNone(env.hands[0])
        env.step((FOCUS, 6))
        self.assertEqual(env.focus[0], tree.id)
        env.step((CLIMB, 6))
        self.assertEqual(env.elevation[0], TREE_HEIGHT)
        env.step((0, 6))
        self.assertEqual(env.bodies[0].position, (4, 4))
        env.step((FOCUS, 6))
        env.step((4, 6))
        self.assertEqual(fruit.portions, 2)
        env.step((TAKE, 6))
        self.assertIsNone(fruit.parent)
        env.step((DESCEND, 6))
        self.assertEqual(env.elevation[0], 0.)
        env.bodies[0].hunger = .5
        env.step((4, 6))
        self.assertEqual(fruit.portions, 1)

    def test_drop_energy_changes_with_gravity(self):
        for gravity, opened in ((9.80665, True), (1.44, False)):
            env = self.controlled()
            env.gravity = gravity
            nut = env.add(NUT, (4, 4), .08, .65, fracture_energy=.6, sealed=True, portions=1)
            env.step((TAKE, 6))
            env.step((DROP, 6))
            self.assertEqual(nut.fractured, opened)
            self.assertEqual(env.food_remaining(), 1)
        with self.assertRaises(ValueError):
            ExperimentHabitat(123, gravity=0.)

    def test_physical_throw_changes_target_and_preserves_objects(self):
        env = self.controlled()
        rock = env.add(ROCK, (4, 4), .8, .9)
        nut = env.add(NUT, (5, 4), .05, .6, fracture_energy=4., sealed=True, portions=1)
        env.step((TAKE, 6))
        env.step((THROW, 6))
        self.assertIsNone(env.hands[0])
        self.assertEqual(rock.cell, (5, 4))
        self.assertTrue(nut.fractured)
        self.assertEqual(env.food_remaining(), 1)
        self.assertEqual(len(env.objects), 2)

    def test_carry_push_and_inspect_are_local(self):
        env = self.controlled()
        branch = env.add(STICK, (4, 4), .25, .45, fracture_energy=2.7)
        remote = env.add(NUT, (8, 8), .05, .65, portions=1, sealed=True, fracture_energy=4.)
        env.step((INSPECT, 6))
        self.assertIn(branch.id, env.inspected[0])
        self.assertNotIn(remote.id, env.inspected[0])
        self.assertFalse(env.inspected[1])
        env.step((TAKE, 6))
        env.step((0, 6))
        self.assertEqual(branch.cell, (4, 3))
        self.assertEqual(env.experiments[0]["carried_steps"], 1)
        env.step((DROP, 6))
        env.step((PUSH, 6))
        self.assertEqual(branch.cell, (4, 2))
        self.assertIsNone(branch.holder)

    def test_only_visible_nearby_peer_actions_supply_demonstration(self):
        env = self.controlled()
        env.add(ROCK, (4, 4), .8, .9)
        env.bodies[1].heading = 1
        env.step((TAKE, 6))
        self.assertFalse(env.last_demonstrations[1])
        env.bodies[1].heading = 3
        env.step((DROP, 6))
        self.assertTrue(env.last_demonstrations[1])
        self.assertEqual(env.last_demonstrations[1][0][0], DROP)
        self.assertFalse(env.last_demonstrations[0])
        self.assertFalse(env.last_demonstrations[1][0][-1] == "inspected")

    def test_no_innate_tool_values_and_observed_transfer(self):
        env = self.controlled()
        env.add(ROCK, (4, 4), .8, .9)
        state = env.observe(0)
        learner = ExperimentLearner("test", 42, Drives(curiosity=.5))
        self.assertEqual(len(state), 33)
        self.assertEqual(learner.action_values(state), [0.]*len(EXPERIMENT_ACTIONS))
        actions = {learner.action(state) for _ in range(1000)}
        self.assertEqual(actions, set(range(len(EXPERIMENT_ACTIONS))))
        effect = (TAKE, *state[20:25], "picked_up")
        before = learner.action_weights(state)[TAKE]
        learner.see_demonstration(effect)
        self.assertGreater(learner.action_weights(state)[TAKE], before)
        self.assertFalse(learner.weights)
        no_curiosity = ExperimentLearner("other", 43, Drives(curiosity=0.))
        no_curiosity.see_demonstration(effect)
        self.assertEqual(no_curiosity.action_weights(state)[TAKE], before)
        learner.learn_experiment(state, TAKE, 0., state, True, 0., [effect])
        self.assertEqual(learner.reproduced_demonstrations[effect], 1)
        self.assertGreater(learner.value(state, TAKE), 0.)

    def test_unknown_objects_outside_sensor_not_in_memory(self):
        env = self.controlled()
        remote = env.add(ROCK, (8, 8), .8, .9)
        env.bodies[0].position, env.bodies[0].heading = (0, 0), 0
        env.observe(0)
        self.assertNotIn(remote.id, env.known[0])
        self.assertFalse(env.known[1])

    def test_real_experiment_is_reproducible_without_refill(self):
        pair = BenchmarkPair(version=5)
        for _ in range(2400):
            if not pair.tick():
                break
        env = pair.env
        self.assertEqual(env.food_remaining()+sum(c["food_eaten"] for c in env.contacts), env.initial_food)
        self.assertGreater(sum(c["nuts_opened"] for c in env.experiments), 0)
        self.assertGreater(sum(c["fruit_eaten"] for c in env.experiments), 0)
        self.assertGreater(sum(c["inspected"] for c in env.experiments), 0)
        self.assertGreater(sum(c["climbed"] for c in env.experiments), 0)
        self.assertGreater(sum(len(s.bot.demonstrations) for s in pair.subjects), 0)
        saved = [s.bot.snapshot() for s in pair.subjects]
        evaluate_pair([s.bot for s in pair.subjects], episodes=2)
        self.assertEqual([s.bot.snapshot() for s in pair.subjects], saved)


if __name__ == "__main__":
    unittest.main()
