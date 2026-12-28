import unittest

from genesis.experiment import BED, CHAIR
from genesis.fauna import SHELTER, MEAT
from genesis.life_benchmark import BenchmarkPair, evaluate_pair
from genesis.rest_trial import (
    RestHabitat, BED_CELL, CHAIR_CELL, TIRED_ENERGY, EXHAUSTED_ENERGY, WAKE_ENERGY, REST,
)
from genesis.shelter_trial import ShelterFoodHabitat


class RestTrialTests(unittest.TestCase):
    def isolated(self, cell=(5, 5), energy=.2):
        env = RestHabitat(123)
        env.cat.health = env.lion.health = 0.
        body = env.bodies[0]
        body.position = cell
        body.fatigue = 1.-energy
        body.hunger = body.thirst = .1
        env.bodies[1].position = (8, 8)
        return env, body

    def test_only_rest_objects_are_added(self):
        for seed in range(10):
            old, new = ShelterFoodHabitat(seed), RestHabitat(seed)
            self.assertEqual(old.food, new.food)
            self.assertEqual(old.water, new.water)
            self.assertEqual(new.food_remaining(), 50)
            self.assertEqual([o.snapshot() for o in old.objects.values()],
                             [new.objects[i].snapshot() for i in old.objects])
            self.assertEqual([a.snapshot() for a in old.animals], [a.snapshot() for a in new.animals])
            self.assertEqual([b.position for b in old.bodies], [b.position for b in new.bodies])
            self.assertEqual(new.bed.kind, BED)
            self.assertEqual(new.chair.kind, CHAIR)
            self.assertIn(BED_CELL, SHELTER)
            self.assertIn(CHAIR_CELL, SHELTER)
            self.assertNotEqual(BED_CELL, CHAIR_CELL)
            self.assertFalse(new.bed.portable or new.chair.portable)
            self.assertEqual(len(new.objects), len(old.objects)+2)
            self.assertEqual(old.animal_rng.getstate(), new.animal_rng.getstate())

    def test_tiredness_alone_does_not_force_rest(self):
        env, b = self.isolated(energy=TIRED_ENERGY)
        self.assertTrue(env.rest_stats(0)["tired"])
        self.assertIsNone(env.required_action(0))
        env.step((1, REST))
        self.assertEqual(b.position, (6, 5))
        self.assertFalse(b.sleeping)

    def test_exhaustion_forces_local_sleep_and_wakes(self):
        env, b = self.isolated(energy=EXHAUSTED_ENERGY)
        self.assertEqual(env.required_action(0), REST)
        food = env.food_remaining()
        origin = b.position
        old_thirst = b.thirst
        ticks = 0
        while env.required_action(0) is not None:
            env.step((1, REST))
            ticks += 1
            self.assertEqual(b.position, origin)
            self.assertLess(ticks, 100)
        self.assertFalse(b.sleeping)
        self.assertGreaterEqual(b.energy+1e-12, WAKE_ENERGY)
        self.assertGreater(b.thirst, old_thirst)
        self.assertEqual(env.food_remaining(), food)
        self.assertEqual(env.rest_counters[0]["exhaustion_sleep_starts"], 1)
        self.assertEqual(env.rest_counters[0]["sleep_ticks_on_ground"], ticks)
        self.assertEqual(env.rest_counters[0]["sleep_completed"], 1)

    def test_chair_improves_awake_rest_and_bed_improves_sleep(self):
        floor, a = self.isolated(energy=.6)
        chair, b = self.isolated(CHAIR_CELL, .6)
        floor.step((REST, REST))
        chair.step((REST, REST))
        self.assertFalse(b.sleeping)
        self.assertEqual(b.resting_on, "chair")
        self.assertGreater(b.energy, a.energy)
        floor, a = self.isolated(energy=.2)
        bed, b = self.isolated(BED_CELL, .2)
        floor.step((REST, REST))
        bed.step((REST, REST))
        self.assertTrue(a.sleeping and b.sleeping)
        self.assertGreater(b.energy, a.energy)
        self.assertEqual(b.resting_on, "bed")
        self.assertEqual(bed.rest_counters[0]["voluntary_sleep_starts"], 1)
        self.assertEqual(bed.rest_counters[0]["sleep_ticks_on_bed"], 1)
        self.assertEqual(bed.contact(0), (4, 3, 4))
        self.assertEqual(bed.contact_summary()["rest_trial"]["bed_cell"], list(BED_CELL))

    def test_sleep_is_not_invulnerability_or_food(self):
        env, b = self.isolated(energy=.01)
        b.thirst = 1.
        b.health = .002
        env.step((REST, REST))
        self.assertFalse(b.alive)
        self.assertFalse(b.sleeping)
        self.assertIsNone(b.resting_on)
        self.assertGreater(b.cumulative_damage["thirst"], 0.)

    def test_lion_attack_wakes_sleeping_person(self):
        env, b = self.isolated(energy=.05)
        env.lion.health = 1.
        env.lion.position = b.position
        env.lion.hunger = .8
        env.lion.cooldown = 0
        for obj in env.objects.values():
            if obj.kind == MEAT:
                obj.portions = 0
        env.step((REST, REST))
        self.assertEqual(env.fauna_contacts[0]["lion_attacks"], 1)
        self.assertTrue(b.alive)
        self.assertFalse(b.sleeping)
        self.assertEqual(env.rest_counters[0]["interrupted_by_attack"], 1)
        self.assertIsNone(env.required_action(0))

    def test_forced_world_ticks_are_not_learned_as_decisions(self):
        pair = BenchmarkPair(version=9)
        self.assertIsInstance(pair.env, RestHabitat)
        env = pair.env
        env.cat.health = env.lion.health = 0.
        body = env.bodies[0]
        body.fatigue = 1.
        before = pair.subjects[0].bot.snapshot()
        for _ in range(5):
            self.assertTrue(pair.tick())
        self.assertEqual(pair.subjects[0].bot.snapshot()["decisions"], before["decisions"])
        self.assertEqual(pair.subjects[0].bot.snapshot()["weights"], before["weights"])
        self.assertEqual(body.ticks, 5)
        self.assertEqual(pair.last_actions[0], REST)
        self.assertEqual(env.rest_counters[0]["sleep_ticks"], 5)
        self.assertEqual(pair.subjects[0].stats(pair, 0)["body"]["energy"], body.energy)

    def test_furniture_perceived_only_on_existing_senses(self):
        env, b = self.isolated((8, 8), .7)
        b.heading = 0
        env.observe(0)
        self.assertNotIn(env.bed.id, env.known[0])
        self.assertNotIn(env.chair.id, env.known[0])
        b.position = BED_CELL
        b.heading = 1
        state = env.observe(0)
        view = env.planning_perception(0, state)
        self.assertIn(f"object:{BED}", view.tags)
        self.assertIn((BED_CELL, f"object:{BED}"), view.sites)
        self.assertTrue(env.known[0][env.bed.id])

    def test_frozen_evaluation_accounts_for_sleep(self):
        pair = BenchmarkPair(version=9)
        bots = [s.bot for s in pair.subjects]
        initial = [b.snapshot() for b in bots]
        evaluation = evaluate_pair(bots, episodes=1)
        self.assertEqual(initial, [b.snapshot() for b in bots])
        self.assertTrue(all(x["mean_steps_alive"] > 0 for x in evaluation))
        self.assertTrue(any(x["experiment_totals"].get("sleep_ticks", 0) > 0 for x in evaluation))


if __name__ == "__main__":
    unittest.main()
