import unittest

from genesis.experiment import TAKE, DROP
from genesis.night_trial import NightHabitat, NightLearner, NightFlame, DEADWOOD
from genesis.life_benchmark import BenchmarkPair, live_observation
from genesis.climate_trial import DAY_TICKS
from genesis.planning import neighbor


class NightTests(unittest.TestCase):
    def setUp(self):
        self.pair = BenchmarkPair(version=35)
        self.env = self.pair.env
        self.env.ticks = 26*DAY_TICKS
        self.env.rain = 0.
        self.env.wind = .1
        self.env.lightning_tick = None

    def test_default_and_darkness_no_wall_or_visual_leak(self):
        e = self.env
        self.assertIsInstance(e,NightHabitat)
        self.assertIsInstance(self.pair.subjects[0].bot,NightLearner)
        b = e.bodies[0]
        cell,d = next((c,d) for c in sorted(e.shelter) for d in range(4) if e.neighbor(c,d)==c)
        b.position,b.heading = cell,d
        self.assertEqual(e.vision_range(cell),0.)
        self.assertEqual(e.visible_cells(cell,d)[0],())
        self.assertEqual(e.perceived_walls(0),0)
        self.assertFalse(e.can_move(0))
        self.assertIn((cell,neighbor(cell,d)),e.touch_edges[0])
        self.assertTrue(e.perceived_walls(0)&(1<<d))
        self.assertEqual(e.night_counts["human_contact_solid"],1)

    def test_light_and_visible_fire(self):
        e = self.env
        obj = next(o for o in e.objects.values() if o.kind==DEADWOOD)
        cell = obj.cell
        self.assertEqual(e.vision_range(cell),0.)
        fire = e.ignite(cell,"test")
        self.assertIsInstance(fire,NightFlame)
        self.assertGreater(e.vision_range(cell),3.)
        self.assertIn(cell,dict(e.visible_cells(cell,0)[0]))
        self.assertEqual(e.fire_counts["night_ignitions"],1)
        e.extinguish(fire)
        self.assertEqual(e.vision_range(cell),0.)

    def test_tree_and_animal_contact_stop_without_permanent_cell_block(self):
        e = self.env
        b=e.bodies[0]
        cell,d = next((c,d) for c in sorted(e.forest_cells-e.tree_cells-e.boulder_cells)
                      for d in range(4) if e.neighbor(c,d) in e.tree_cells)
        b.position,b.heading=cell,d
        target=neighbor(cell,d)
        self.assertFalse(e.can_move(0))
        self.assertEqual(e.night_counts["human_contact_tree"],1)
        self.assertEqual(e.neighbor(cell,d),target)
        self.assertIn(target,e.tree_contact[0])
        cell,d=next((c,d) for c in sorted(e.clearing-e.shelter-e.pond_cells-e.boulder_cells)
                    for d in range(4) if e.neighbor(c,d)!=c and e.neighbor(c,d) in e.grass)
        b.position,b.heading=cell,d
        e.sheep[0].position=neighbor(cell,d)
        self.assertFalse(e.can_move(0))
        self.assertEqual(e.night_counts["human_contact_animal"],1)

    def test_animal_activity_and_vision(self):
        e=self.env
        self.assertTrue(e.lion_active())
        self.assertEqual(e.vision_range(e.lion.position,"lion"),0.)
        self.assertTrue(e.sheep_should_rest(e.sheep[0]))
        self.assertFalse(e.should_wander(e.lion) and not e.lion_active())
        e.ticks+=DAY_TICKS//2
        self.assertFalse(e.lion_active())
        self.assertIsNone(e.human_or_cat_prey())
        self.assertFalse(e.should_wander(e.lion))
        self.assertFalse(e.sheep_should_rest(e.sheep[0]))
        self.assertGreater(e.vision_range(e.lion.position,"lion"),0.)

    def test_animal_tactile_collision(self):
        e=self.env
        sheep=e.sheep[0]
        cell,d=next((c,d) for c in sorted(e.shore) for d in range(4) if neighbor(c,d) in e.pond_cells)
        sheep.position=cell
        self.assertFalse(e.move_sheep(sheep,neighbor(cell,d)))
        self.assertEqual(sheep.position,cell)
        self.assertEqual(sheep.counters["dark_solid_contacts"],1)

    def test_fire_transport_embers_and_mass(self):
        e=self.env
        o=next(o for o in e.objects.values() if o.kind==DEADWOOD)
        e.bodies[0].position=o.cell
        fire=e.ignite(o.cell,"test")
        e.focus[0]=fire.id
        e.apply_object_action(0,TAKE)
        held=e.held(0)
        self.assertIsInstance(held,NightFlame)
        self.assertEqual(held.holder,0)
        self.assertIn(held.id,e.carried_fires)
        self.assertTrue(e.contact_summary()["night_v35"]["fuel"]["conserved"])
        dest=next(e.neighbor(o.cell,d) for d in range(4) if e.neighbor(o.cell,d)!=o.cell)
        e.bodies[0].position=dest
        e.tick_fire()
        self.assertEqual(held.cell,dest)
        self.assertGreater(e.perceived_light(dest),0.)
        e.apply_object_action(0,DROP)
        self.assertIsNone(e.held(0))
        self.assertEqual(e.flames[dest].id,held.id)
        self.assertTrue(e.contact_summary()["night_v35"]["fuel"]["conserved"])
        e.rain=.25
        for _ in range(600):
            e.ticks+=1
            e.tick_fire()
        self.assertFalse(e.flames)
        self.assertGreater(e.fire_counts["ember_ticks"],0)
        self.assertTrue(e.contact_summary()["night_v35"]["fuel"]["conserved"])
        self.assertTrue(e.contact_summary()["night_v35"]["deadwood"]["conserved"])

    def test_normal_learning_and_report(self):
        p=BenchmarkPair(version=35)
        for _ in range(300):
            if p.env.finished:
                break
            p.tick()
        result=live_observation(p,"night")
        self.assertEqual(result["schema"],"genesis-live-observation-v35")
        self.assertTrue(result["contacts"]["night_v35"]["fuel"]["conserved"])
        self.assertTrue(p.env.food_regrowth_stats()["conserved"])
        self.assertEqual(p.env.water_balance(),p.env.source_initial_ml)


if __name__=="__main__":
    unittest.main()
