import json
import unittest

from genesis.adaptation_trial import AdaptationHabitat, AdaptationSession, AdaptationLearner
from genesis.experiment import TREE, FRUIT, TAKE
from genesis.fauna import SHELTER, DOOR_IN, DOOR_OUT, WATER_CELL
from genesis.landscape_trial import LandscapeHabitat, LandscapeLearner
from genesis.learning import local_cells
from genesis.life_benchmark import BenchmarkPair, evaluate_pair
from genesis.water_trial import Vessel, DIP, SOURCE_ML
from genesis.rest_trial import REST


class LandscapeTests(unittest.TestCase):
    def setUp(self):
        self.env = LandscapeHabitat(10000)

    def test_dimensions_and_resources(self):
        e = self.env
        old = AdaptationHabitat(10000)
        self.assertEqual(e.size, 30)
        self.assertEqual(old.size, 9)
        self.assertEqual(e.water, {WATER_CELL})
        self.assertEqual(e.min_cell,-10)
        self.assertEqual(e.food, old.food)
        self.assertEqual([b.position for b in e.bodies],[b.position for b in old.bodies])
        self.assertEqual(e.lion.position,old.lion.position)
        self.assertTrue(all(e.objects[oid].snapshot()==o.snapshot() for oid,o in old.objects.items()))
        self.assertEqual(old.water, {WATER_CELL})
        self.assertEqual(e.initial_food, 54)
        self.assertEqual(old.initial_food, 50)
        self.assertEqual(len([o for o in e.objects.values() if o.kind == TREE]), 6)
        self.assertEqual(sum(o.portions for o in e.objects.values() if o.kind == FRUIT), 12)
        self.assertEqual(len(e.boulders), 2)
        self.assertEqual(len(old.boulders), 1)
        self.assertEqual(len(e.food), 6)
        self.assertTrue(all(c not in old.food for c in e.additional_tree_cells))
        self.assertEqual(e.water_balance(), SOURCE_ML)
        occupied = set(e.food)|{e.water_cell}|set(SHELTER)|{DOOR_OUT}|{b.position for b in e.bodies}|{a.position for a in e.animals}
        for rock in e.boulders:
            self.assertNotIn(rock.cell, occupied)
            self.assertFalse(rock.portable)
            self.assertFalse(any(o.cell == rock.cell for o in e.objects.values() if o.id != rock.id))
        self.assertEqual(len(e.boulder_cells), 2)
        self.assertTrue(all(e.inside(o.cell) for o in e.objects.values()))
        self.assertEqual(e.contact_summary()["landscape_trial"]["dimensions_m"], [60.,60.])

    def test_edges_and_sight_use_real_extent(self):
        e = self.env
        self.assertEqual(e.neighbor((8,8),1), (9,8))
        self.assertEqual(e.neighbor((19,19),1), (19,19))
        self.assertEqual(e.neighbor((19,19),2), (19,19))
        self.assertEqual(e.neighbor((-10,-10),3), (-10,-10))
        self.assertEqual(e.neighbor((0,4),3), (-1,4))
        self.assertEqual(e.neighbor((0,0),3), (0,0))
        self.assertFalse(e.line_clear((0,0),(-2,0)))
        self.assertFalse(e.line_clear((0,0),(0,-2)))
        self.assertEqual(e.neighbor(DOOR_OUT,3), DOOR_IN)
        self.assertEqual(e.neighbor((1,0),1), (1,0))
        visible, smell = local_cells((15,15),1,30,-10)
        self.assertIn((19,15), dict(visible))
        self.assertNotIn((20,15), dict(visible))
        self.assertNotIn((15,15), dict(smell))
        self.assertIn((17,15), dict(smell))
        self.assertNotIn((18,15), dict(smell))
        self.assertIn((19,15), dict(e.visible_cells((15,15),1)[0]))

    def test_two_boulders_block_light_and_movement(self):
        e = self.env
        for rock in e.boulders:
            x,y = rock.cell
            left,right = (x-1,y),(x+1,y)
            self.assertEqual(e.neighbor(left,1), left)
            self.assertEqual(e.neighbor(right,3), right)
            self.assertFalse(e.line_clear(left,right))
            self.assertTrue(e.line_clear((x-1,y-1),(x+1,y-1)))
            e.lion.position = left
            self.assertNotIn(rock.cell, [cell for _,cell in e.animal_neighbors(e.lion,left)])
            e.move_animal(e.lion,right)
            self.assertNotEqual(e.lion.position, rock.cell)
            for _ in range(5):
                if e.lion.position != right:
                    e.move_animal(e.lion,right)
            self.assertEqual(e.lion.position,right)

    def test_boulders_not_available_as_hidden_knowledge(self):
        e = self.env
        e.lion.health = e.cat.health = 0.
        e.bodies[0].position = (19,-10)
        e.bodies[0].heading = 0
        state = e.observe(0)
        view = e.planning_perception(0,state)
        self.assertFalse(view.known_boulders)
        session = AdaptationSession()
        for i, rock in enumerate(e.boulders):
            e.bodies[0].position = (rock.cell[0]-1,rock.cell[1])
            e.bodies[0].heading = 1
            state = e.observe(0)
            view = e.planning_perception(0,state)
            self.assertEqual(set(view.known_boulders), {r.cell for r in e.boulders[:i+1]})
            self.assertNotIn(rock.cell, view.cells)
            session.perceive(view)
            self.assertNotIn(rock.cell,session.paths(view))
        self.assertFalse(e.known[1])

    def test_central_water_and_actual_balance(self):
        e = self.env
        e.bodies[0].position = (15,15)
        self.assertFalse(e.source_reachable(0))
        e.bodies[0].position = e.water_cell
        self.assertTrue(e.source_reachable(0))
        vessel = next(o for o in e.objects.values() if isinstance(o,Vessel) and o.cell==e.water_cell)
        e.focus[0] = vessel.id
        e.apply_object_action(0, TAKE)
        e.apply_object_action(0, DIP)
        self.assertEqual(vessel.water_ml,500)
        self.assertEqual(e.source_ml,SOURCE_ML-500)
        self.assertEqual(e.water_balance(),SOURCE_ML)
        source_remaining = e.source_ml
        e.water_totals["animal_drunk_ml"] += e.take_source(source_remaining)
        self.assertFalse(e.water)
        self.assertFalse(e.source_reachable(0))
        self.assertEqual(e.water_balance(),SOURCE_ML)

    def test_historical_landscape_and_unchanged_learning(self):
        pair = BenchmarkPair(version=19)
        self.assertIs(type(pair.env), LandscapeHabitat)
        self.assertIs(type(pair.subjects[0].bot), LandscapeLearner)
        self.assertIs(LandscapeLearner.planning_action, AdaptationLearner.planning_action)
        self.assertIs(LandscapeLearner.cover_choice, AdaptationLearner.cover_choice)
        self.assertEqual(BenchmarkPair(version=18).env.size,9)
        replica = LandscapeHabitat(10000)
        self.assertEqual(pair.env.food, replica.food)
        self.assertEqual([o.snapshot() for o in pair.env.objects.values()],
                         [o.snapshot() for o in replica.objects.values()])
        for _ in range(250):
            if not pair.tick():
                break
            self.assertTrue(pair.env.food_regrowth_stats()["conserved"])
            self.assertEqual(pair.env.water_balance(),SOURCE_ML)
        data = pair.env.contact_summary()
        self.assertEqual(data,json.loads(json.dumps(data,allow_nan=False)))
        bots = [s.bot for s in pair.subjects]
        before = [b.snapshot() for b in bots]
        evaluation = evaluate_pair(bots, episodes=1)
        self.assertEqual(len(evaluation), 2)
        self.assertEqual(before,[b.snapshot() for b in bots])


if __name__ == "__main__":
    unittest.main()
