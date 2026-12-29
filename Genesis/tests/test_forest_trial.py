import json
import unittest

from genesis.experiment import TREE, FRUIT, TAKE
from genesis.fauna import SHELTER
from genesis.forest_trial import ForestHabitat, ForestLearner
from genesis.landscape_trial import LandscapeLearner
from genesis.life_benchmark import BenchmarkPair, evaluate_pair
from genesis.learning import DIRECTIONS
from genesis.water_trial import Vessel, DIP


class ForestTests(unittest.TestCase):
    def setUp(self):
        self.env = ForestHabitat(10000)

    def test_seeded_layout_and_food(self):
        for seed in range(10000,10016):
            e = ForestHabitat(seed)
            self.assertEqual(len(e.tree_cells),72)
            self.assertEqual(len([o for o in e.objects.values() if o.kind==TREE]),72)
            self.assertEqual(len([o for o in e.objects.values() if o.kind==FRUIT]),6)
            self.assertTrue(e.tree_cells.isdisjoint(e.clearing))
            self.assertTrue(set(e.food)<=e.clearing)
            self.assertTrue(set(SHELTER)<=e.clearing)
            self.assertEqual(len(e.boulders),2)
            self.assertIn(e.boulders[0].cell,e.clearing)
            self.assertIn(e.boulders[1].cell,e.forest_cells)
            self.assertTrue(all(o.cell not in e.pond_cells for o in e.objects.values()))
            self.assertTrue(all(b.position not in e.pond_cells for b in e.bodies))
            self.assertIn(e.lion.position,e.forest_cells)
            self.assertEqual(e.initial_food,54)
            self.assertEqual(e.food,e.natural_capacity)
            self.assertTrue(e.food_regrowth_stats()["conserved"])
            self.assertEqual(e.water_balance(),8000000)
        replica=ForestHabitat(10000)
        self.assertEqual(replica.tree_cells,self.env.tree_cells)
        self.assertEqual(replica.lion.position,self.env.lion.position)

    def test_shore_and_water_conservation(self):
        e=self.env
        for cell in e.shore:
            e.bodies[0].position=cell
            self.assertTrue(e.source_reachable(0))
            for direction,(dx,dy) in enumerate(DIRECTIONS):
                if (cell[0]+dx,cell[1]+dy) in e.pond_cells:
                    self.assertEqual(e.neighbor(cell,direction),cell)
                    self.assertNotIn((cell[0]+dx,cell[1]+dy),[p for _,p in e.animal_neighbors(e.cat,cell)])
        e.bodies[0].position=(15,15)
        self.assertFalse(e.source_reachable(0))
        vessel=next(o for o in e.objects.values() if isinstance(o,Vessel) and o.cell in e.shore)
        e.bodies[0].position=vessel.cell
        e.focus[0]=vessel.id
        e.apply_object_action(0,TAKE)
        e.apply_object_action(0,DIP)
        self.assertEqual(vessel.water_ml,500)
        self.assertEqual(e.source_ml,7999500)
        self.assertEqual(e.water_balance(),8000000)
        e.water_totals["animal_drunk_ml"]+=e.take_source(e.source_ml)
        self.assertFalse(e.water)
        self.assertFalse(e.source_reachable(0))

    def test_lion_leaves_forest_for_need_not_idle(self):
        e=self.env
        lion=e.lion
        lion.position=(-1,4)
        lion.hunger=.2
        lion.behavior="forest_roaming"
        self.assertNotIn((0,4),[c for _,c in e.animal_neighbors(lion,lion.position)])
        self.assertIn((0,4),[c for _,c in e.animal_neighbors(e.cat,lion.position)])
        lion.hunger=.7
        self.assertIn((0,4),[c for _,c in e.animal_neighbors(lion,lion.position)])
        lion.hunger=.2
        lion.behavior="seeking_water"
        self.assertIn((0,4),[c for _,c in e.animal_neighbors(lion,lion.position)])
        lion.position=(0,4)
        lion.behavior="resting"
        e.wander_animal(lion)
        self.assertEqual(lion.position,(-1,4))
        self.assertEqual(lion.behavior,"returning_to_forest")
        lion.hunger=.7
        e.wander_animal(lion)
        self.assertEqual(lion.behavior,"searching_prey")
        self.assertIn(e.patrol_goals["lion"][1],e.clearing)
        self.assertNotIn(e.patrol_goals["lion"][1],e.pond_cells)

    def test_trunk_occlusion_not_a_wall(self):
        e=self.env
        found=False
        for x,y in sorted(e.tree_cells):
            a,b=(x-1,y),(x+1,y)
            if not (e.inside(a) and e.inside(b)) or a in e.tree_cells or b in e.tree_cells:
                continue
            if a in e.boulder_cells or b in e.boulder_cells:
                continue
            self.assertFalse(e.line_clear(a,b))
            self.assertTrue(e.line_clear(a,(x,y)))
            self.assertEqual(e.neighbor(a,1),(x,y))
            found=True
            break
        self.assertTrue(found)

    def test_default_preserves_learning_and_private_discovery(self):
        p=BenchmarkPair(version=21)
        self.assertIs(type(p.env),ForestHabitat)
        self.assertIs(type(p.subjects[0].bot),ForestLearner)
        self.assertIs(ForestLearner.planning_action,LandscapeLearner.planning_action)
        self.assertIs(ForestLearner.cover_choice,LandscapeLearner.cover_choice)
        self.assertFalse(p.env.bodies[0].memory.water)
        self.assertEqual(len(BenchmarkPair(version=19).env.boulders),2)
        for _ in range(250):
            if not p.tick():
                break
            self.assertTrue(p.env.food_regrowth_stats()["conserved"])
            self.assertEqual(p.env.water_balance(),8000000)
        data=p.env.contact_summary()
        self.assertEqual(data,json.loads(json.dumps(data,allow_nan=False)))
        self.assertEqual(sum(p.env.zone_counters["lion"][k] for k in ("clearing_ticks","forest_ticks")),p.env.lion.ticks)
        bots=[s.bot for s in p.subjects]
        before=[b.snapshot() for b in bots]
        self.assertEqual(len(evaluate_pair(bots,episodes=1)),2)
        self.assertEqual(before,[b.snapshot() for b in bots])


if __name__=="__main__":
    unittest.main()
