import unittest
import numpy as np
from test_habitat import fixture
from genesis.ecosystem import Ecosystem
from genesis.local_weather import LocalWeather, SUMMER_START
from genesis.population import Population


class LocalWeatherTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.world=fixture()

    def model(self):
        return Ecosystem(self.world,calendar_offset_days=SUMMER_START)

    def test_calendar_season_and_cooling(self):
        winter=Ecosystem(self.world)
        summer=self.model()
        self.assertEqual(winter.calendar_time(0).isoformat(),"2026-01-01T08:00:00")
        self.assertEqual(summer.calendar_time(0).isoformat(),"2026-07-01T08:00:00")
        self.assertGreater(summer.temperature[summer.start]-winter.temperature[winter.start],12.)
        self.assertGreater(summer.food[1,summer.start],0.)
        e=LocalWeather(summer)
        outside=e.microclimate(0,0,False,7*3600)[1]
        cave=e.microclimate(0,0,True,7*3600)[1]
        self.assertGreater(outside,cave)
        self.assertEqual(summer.calendar_time(365).date().isoformat(),"2027-07-01")

    def test_fire_consumes_finite_fuel_and_stops_in_rain(self):
        m=self.model()
        e=LocalWeather(m)
        b,a=map(int,np.argwhere(e.land)[0])
        e.moisture[:]=.025
        e.schedule=[]
        e.burning[b,a]=True
        before=e.fuel.sum()
        food_before=m.food[8,m.wildlife.home[0]]
        e.advance(30.,30.)
        self.assertGreater(e.stats["fuel_kg_burned"],0.)
        self.assertAlmostEqual(before-e.fuel.sum(),e.stats["fuel_kg_burned"],places=7)
        self.assertAlmostEqual(food_before-m.food[8,m.wildlife.home[0]],e.stats["fuel_kg_burned"],places=6)
        self.assertTrue(e.fire_frame)
        self.assertFalse((e.burning&~e.land).any())
        e.moisture[:]=.94
        e.advance(60,30)
        self.assertFalse(e.burning.any())
        self.assertFalse(e.fire_frame)
        self.assertFalse(m.wildlife.fire_positions)
        self.assertTrue((e.fuel>=0).all())

    def test_reproducible_lightning_and_fire(self):
        a,b=LocalWeather(self.model()),LocalWeather(self.model())
        for day in range(8):
            for e in (a,b):
                e.model.day=day
                if day:
                    e.new_day()
                for second in range(120,86401,120):
                    e.advance(second,120.)
        self.assertEqual(a.report(),b.report())
        self.assertTrue(np.array_equal(a.fuel,b.fuel))
        self.assertGreater(a.stats["lightning_strikes"],0)
        self.assertGreater(a.stats["lightning_ignitions"],0)
        self.assertGreater(a.stats["fuel_kg_burned"],0)

    def test_fire_is_perceived_not_preloaded(self):
        p=Population(self.model())
        v=p.people[0]
        self.assertFalse(v.known_fires)
        self.assertIsNone(v.fire_target)
        cell=next(c for c in p.nav.plants if not p.nav.sheltered(c))
        v.body.position=cell
        x,y=p.nav.xy(cell)
        p.weather.fire_frame=((x,y,.9),)
        p._sense(v,45.,())
        self.assertEqual(len(v.known_fires),1)
        self.assertEqual(v.counters["fire_cells_seen"],1)
        self.assertGreater(v.fire_heat,0.)
        self.assertIn("first_fire_seen",[e["kind"] for e in p.events])
        self.assertFalse(p.people[1].known_fires)
        p._sense(v,45.,())
        self.assertEqual(v.counters["fire_cells_seen"],1)
        v.known_fires.clear()
        v.body.heading=0
        from genesis.learning import DIRECTIONS
        dx,dy=DIRECTIONS[0]
        p.weather.fire_frame=((x+dx*100,y-dy*100,.9),)
        p._sense(v,45.,())
        self.assertFalse(v.known_fires)
        self.assertEqual(v.plume_direction,0)
        self.assertEqual(v.counters["smoke_plumes_seen"],1)


if __name__=="__main__":
    unittest.main()
