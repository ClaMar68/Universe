import unittest
from unittest.mock import patch
import numpy as np
from test_habitat import fixture
from genesis.ecosystem import Ecosystem
from genesis.local_weather import LocalWeather, SUMMER_START
from genesis.population import Population, MAX_STRIDE, WALK_SPEED, CELL, STEP, SHARE, WRAP_MATERIAL, TURN_LEFT, offset, distance


class Population13Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.world=fixture()

    def create(self):
        return Population(Ecosystem(self.world,calendar_offset_days=SUMMER_START))

    def test_motion_turns_without_waiting_for_next_decision(self):
        p=self.create()
        a=p.people[0]
        cell,d1,d2=next((c,i,j) for c in p.nav.plants for i in range(4) for j in range(4)
                        if i!=j and (i-j)%2 and p.nav.edge(c,i) and p.nav.edge(offset(c,i),j))
        a.body.position=cell
        a.route=(d1,d2)
        a.goal=offset(offset(cell,d1),d2)
        def select(person,state):
            return (d1,2) if person is a else (TURN_LEFT,1)
        with patch.object(p,"_choose",side_effect=select):
            p._begin()
        self.assertEqual(a.motion,(d1,d2))
        corner=p.frame(CELL/WALK_SPEED)[0]
        self.assertTrue(corner.moving)
        self.assertEqual((corner.x,corner.y),p.nav.xy(offset(cell,d1)))
        after=p.frame(2*CELL/WALK_SPEED)[0]
        self.assertEqual((after.x,after.y),p.nav.xy(a.goal))
        self.assertFalse(after.moving)
        self.assertGreater(MAX_STRIDE*CELL/WALK_SPEED,STEP-2)
        p._complete()
        self.assertAlmostEqual(a.counters["walking_seconds"],2*CELL/WALK_SPEED)
        self.assertAlmostEqual(a.counters["walking_seconds"]+a.counters["navigation_idle_seconds"],STEP)

    def test_food_sharing_conserves_resources_and_requires_contact(self):
        p=self.create()
        a,b=p.people
        cell=next(c for c in p.nav.plants if p._plant_stock(c)>.2)
        a.body.position=b.body.position=cell
        a.carried+=p._take(cell,.18)
        before=p.ledger["plant_kg_removed"]
        states=[p._sense(v,45.,()) for v in p.people]
        self.assertGreater(a.bot.action_weights(states[0])[SHARE],0.)
        p.plan=((SHARE,0,cell,cell,states[0],False),(TURN_LEFT,0,cell,cell,states[1],False))
        p._complete()
        self.assertAlmostEqual(float(b.carried.sum()),.10)
        self.assertAlmostEqual(float(a.carried.sum()),.08)
        self.assertAlmostEqual(p.ledger["plant_kg_removed"],before)
        self.assertAlmostEqual(p.report()["food_balance_error_kg"],0.)
        self.assertGreater(a.peer_affinity,0.)
        a.body.position=cell
        b.body.position=next(c for c in p.nav.plants if distance(c,cell)>100)
        state=p._sense(a,45.,())
        self.assertEqual(a.bot.action_weights(state)[SHARE],0.)

    def test_cover_memory_requires_actual_wearing(self):
        p=self.create()
        a,b=p.people
        self.assertFalse(a.warmth_memory)
        cell=a.body.position
        item=p.materials._add("hide",1.,cell,area=.9,wet=.1)
        item.owner=a.name
        a.hands=[item.identity]
        states=[p._sense(v,45.,()) for v in p.people]
        p.plan=((WRAP_MATERIAL,0,cell,cell,states[0],False),
                (TURN_LEFT,0,b.body.position,b.body.position,states[1],False))
        p._complete()
        self.assertGreater(a.warmth_memory["hide"],1.)
        self.assertFalse(b.warmth_memory)
        self.assertIn("experienced_cover_warmth",[e["kind"] for e in p.milestones.values()])

    def test_cold_wake_allows_awake_decisions(self):
        p=self.create()
        a=p.people[0]
        a.sleep_ticks=0
        a.body.fatigue=.99
        a.wake_until=p.ticks+20
        state=p._sense(a,45.,())
        p._choose(a,state)
        self.assertEqual(a.sleep_ticks,0)
        a.wake_until=p.ticks
        p._choose(a,state)
        self.assertGreater(a.sleep_ticks,0)

    def test_wood_fuel_is_finite_and_lasts_beyond_surface_fire(self):
        m=Ecosystem(self.world,calendar_offset_days=SUMMER_START)
        e=LocalWeather(m,tree_fuel=True)
        b,a=np.unravel_index(e.wood_fuel.argmax(),e.shape)
        self.assertGreater(e.wood_fuel[b,a],0.)
        e.schedule=[]
        e.fuel[b,a]=0.
        e.moisture[:]=.8
        e.wood_moisture[:]=.2
        e.burning[b,a]=True
        before=e.wood_fuel.sum()
        e.advance(30.,30.)
        self.assertTrue(e.burning[b,a])
        self.assertLess(e.wood_fuel.sum(),before)
        self.assertAlmostEqual(e.report()["standing_wood_balance_error_kg"],0.,places=6)
        e.wood_moisture[:]=.95
        e.advance(60.,30.)
        self.assertFalse(e.burning[b,a])
        self.assertGreater(e.stats["longest_cell_fire_seconds"],0.)

    def test_smoke_smell_does_not_reveal_exact_position(self):
        p=self.create()
        a=p.people[0]
        a.body.position=next(c for c in p.nav.plants if not p.nav.sheltered(c))
        a.body.heading=0
        x,y=p.nav.xy(a.body.position)
        p.weather.fire_frame=((x+100.,y,.8),)
        with patch.object(p.weather,"atmosphere",return_value=(20.,0.,.3,(-3.,0.),False)):
            p._sense(a,45.,())
        self.assertFalse(a.known_fires)
        self.assertIsNone(a.fire_target)
        self.assertEqual(a.fire_cue,"smoke_smell")
        self.assertEqual(a.plume_direction,1)


if __name__=="__main__":
    unittest.main()
