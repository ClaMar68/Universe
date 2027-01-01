import unittest
from math import hypot

from genesis.comfort_trial import ComfortHabitat,TABLE_HEIGHT,TABLE_CAPACITY
from genesis.home_trial import HomeHabitat,HomeLearner
from genesis.life_benchmark import BenchmarkPair,live_observation,evaluate_pair
from genesis.life_seeds import LifeSeeds
from genesis.experiment import DROP,TAKE,LOOSE_FOOD
from genesis.community_trial import GATHER
from genesis.foresight_trial import REGROWTH_TICKS
from genesis.learning import TURN_LEFT
from genesis.rest_trial import REST


class HomeTrialTests(unittest.TestCase):
    def setUp(self):
        self.pair = BenchmarkPair(version=27,seeds=LifeSeeds.fixed())
        self.env = self.pair.env
        self.env.cat.health = self.env.lion.health = 0.
        for b in self.env.bodies:
            b.fatigue = .1
            b.hunger = .8

    def test_expanded_shelter_and_safe_placement(self):
        e = self.env
        self.assertIs(type(e),HomeHabitat)
        self.assertIs(type(self.pair.subjects[0].bot),HomeLearner)
        self.assertEqual(len(e.shelter),9)
        self.assertFalse(e.shelter&e.pond_cells)
        self.assertFalse(e.shelter&e.shore)
        self.assertFalse(e.shelter&e.boulder_cells)
        self.assertFalse(e.shelter&e.tree_cells)
        self.assertEqual(e.initial_food,ComfortHabitat(10000).initial_food)
        self.assertEqual(e.source_initial_ml,8000000)
        self.assertTrue(all(o.cell in e.shelter for o in (*e.beds,*e.chairs,e.table)))
        self.assertFalse(any(o.cell==e.door_in for o in (*e.beds,*e.chairs,e.table)))
        report=e.contact_summary()["home_trial"]
        self.assertAlmostEqual(report["distance_reduction_fraction"],.4846117968)
        self.assertEqual(report["shelter_size_m"],[6,6])
        self.assertEqual(live_observation(self.pair,"test")["experiment_version"],27)

    def test_real_door_and_old_walls_removed(self):
        e = self.env
        self.assertEqual(e.neighbor(e.door_in,1),e.door_out)
        self.assertEqual(e.neighbor(e.door_out,3),e.door_in)
        self.assertEqual(e.neighbor((3,3),1),(3,3))
        self.assertEqual(e.neighbor((0,0),3),(-1,0))
        self.assertFalse(e.line_clear((3,3),(4,3)))
        self.assertTrue(e.line_clear(e.door_in,e.door_out))
        self.assertTrue(e.line_clear((0,0),(1,0)))
        self.assertNotIn(e.door_in,[cell for _,cell in e.animal_neighbors(e.lion,e.door_out)])
        e.bodies[0].position,e.bodies[1].position=e.door_in,e.door_out
        e.step((1,3))
        self.assertEqual([b.position for b in e.bodies],[e.door_out,e.door_in])

    def test_table_source_is_on_table_and_both_eat_seated(self):
        e = self.env
        source = e.table_supply
        self.assertEqual(source.supported_by,e.table.id)
        self.assertEqual(source.height,TABLE_HEIGHT)
        self.assertEqual(source.cell,e.table.cell)
        self.assertEqual(source.portions,4)
        self.assertEqual(sum(e.food.get(cell,0) for cell in e.shelter),0)
        for i,b in enumerate(e.bodies):
            b.position=e.chairs[i].cell
            self.assertTrue(e.reachable(i,source))
            self.assertTrue(e.food_here(i))
            view=e.planning_perception(i,e.observe(i))
            self.assertIn("food",view.tags)
        e.step((4,4))
        self.assertEqual(source.portions,2)
        self.assertEqual([b.resting_on for b in e.bodies],["chair","chair"])
        self.assertEqual([c["seated_table_food_eaten"] for c in e.comfort_counters],[1,1])
        self.assertEqual([c["food_eaten"] for c in e.contacts],[1,1])
        self.assertTrue(e.food_regrowth_stats()["conserved"])
        self.assertAlmostEqual(e.shelter_stock(),2)

    def test_deposit_standing_and_shared_stock_conserved(self):
        e = self.env
        cell=next(c for c,n in e.food.items() if n)
        e.bodies[0].position=cell
        e.apply_object_action(0,GATHER)
        self.assertEqual(e.held(0).portions,1)
        e.bodies[0].position=e.table.cell
        e.focus[0]=e.table.id
        e.apply_object_action(0,DROP)
        items=[o for o in e.table_items() if o is not e.table_supply]
        self.assertEqual(len(items),1)
        self.assertEqual(items[0].portions,1)
        self.assertEqual(items[0].height,TABLE_HEIGHT)
        self.assertEqual(e.shelter_stock(),5)
        self.assertTrue(e.food_regrowth_stats()["conserved"])
        e.bodies[1].position=e.chairs[1].cell
        e.focus[1]=items[0].id
        e.apply_object_action(1,TAKE)
        self.assertEqual(e.held(1).id,items[0].id)
        self.assertTrue(e.food_regrowth_stats()["conserved"])

    def test_regrowth_refills_source_only_not_deposits(self):
        e=self.env
        for i,b in enumerate(e.bodies):
            b.position=e.chairs[i].cell
        for _ in range(2):
            for b in e.bodies:
                b.hunger=.9
            e.step((4,4))
        self.assertEqual(e.table_supply.portions,0)
        self.assertTrue(e.food_regrowth_stats()["conserved"])
        deposit=e.add(LOOSE_FOOD,e.table.cell,.25,.1,portions=1,height=TABLE_HEIGHT,supported_by=e.table.id)
        cell=next(c for c,n in e.food.items() if n)
        e.food[cell]-=1
        e.natural_food[cell]-=1
        e.ticks=REGROWTH_TICKS
        e.regrow_food()
        self.assertEqual(e.table_supply.portions,4)
        self.assertEqual(deposit.portions,1)
        self.assertEqual(e.regrown_food,5)
        self.assertTrue(e.food_regrowth_stats()["conserved"])
        self.assertEqual(e.food.get(e.table.cell,0),0)
        e.regrow_food()
        self.assertEqual(e.regrown_food,5)

    def test_evaluation_matches_version(self):
        for _ in range(25):
            self.pair.tick()
        bots=[s.bot for s in self.pair.subjects]
        before=[b.snapshot() for b in bots]
        result=evaluate_pair(bots,episodes=1)
        self.assertEqual(len(result),2)
        self.assertEqual([b.snapshot() for b in bots],before)


if __name__=="__main__":
    unittest.main()
