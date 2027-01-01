import unittest
from unittest.mock import patch
from tempfile import TemporaryDirectory
import json
import numpy as np

from test_habitat import fixture
from genesis.ecosystem import Ecosystem
from genesis.local_weather import SUMMER_START
from genesis.population import Population, TASTE_MATERIAL, DIP_MATERIAL, VERSION
from genesis.materials import MASS_LIMIT, NATURAL_CAVITIES
from genesis.foresight import Foresight


class Population110Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.world=fixture()

    def create(self):
        return Population(Ecosystem(self.world,20334247,calendar_offset_days=SUMMER_START))

    def bank(self,p):
        return next(c for c in p.nav.plants if p.nav.drinkable(c)) if any(p.nav.drinkable(c) for c in p.nav.plants) else next((x,y) for x in range(-100,101) for y in range(-100,101) if p.nav.drinkable((x,y)))

    def take(self,p,actor,item):
        m=p.materials
        m._remove_from_ground(item)
        item.owner=actor.name
        actor.hands.append(item.identity)

    def test_fill_carry_store_drink_and_balance(self):
        p=self.create()
        a,b=p.people
        m=p.materials
        bank=self.bank(p)
        a.body.position=bank
        self.assertFalse(a.water_fills or a.water_uses or b.water_fills or b.water_uses)
        seed=m._add("seed_shell",.24,bank)
        self.take(p,a,seed)
        i=p.wildlife.home[5]
        before=p.wildlife.water_budget
        source=float(p.model.surface_water[i])
        m.interact(a,"dip_material")
        self.assertEqual(a.last_material_result,"retained_water")
        self.assertAlmostEqual(seed.water_l,seed.capacity_l)
        self.assertAlmostEqual(before-p.wildlife.water_budget,seed.water_l,places=7)
        self.assertAlmostEqual(source-p.model.surface_water[i],seed.water_l,places=6)
        self.assertIn(seed.form,a.water_fills)
        self.assertFalse(a.water_uses or b.water_fills or b.water_uses)
        start=seed.water_l
        m.transport_water(a,80.)
        self.assertGreater(seed.water_l,0.)
        self.assertLess(seed.water_l,start)
        self.assertGreater(m.stats["water_l_m"],0.)
        cave=next(c for c in a.known_cells if p.nav.sheltered(c))
        a.body.position=cave
        self.assertFalse(p.nav.drinkable(cave))
        m.interact(a,"put_material")
        self.assertIsNone(seed.owner)
        b.body.position=cave
        b.body.thirst=.8
        m.interact(b,"taste_material")
        self.assertLess(b.body.thirst,.8)
        self.assertIn(seed.form,b.water_uses)
        self.assertFalse(b.water_fills)
        self.assertEqual(m.stats["vessel_drinks"],1)
        self.assertAlmostEqual(m.water_report(p.people)["balance_error_l"],0.,places=7)
        self.assertTrue(p.progress()["water"]["people_discovering_drink"])

    def test_natural_shape_and_no_free_water(self):
        p=self.create()
        a=p.people[0]
        m=p.materials
        bank=self.bank(p)
        a.body.position=bank
        for kind in NATURAL_CAVITIES:
            self.assertTrue(any(v.kind==kind and v.capacity_l>0 and v.water_l==0 for v in m.items.values()))
        clay=m._add("clay",.45,bank)
        self.take(p,a,clay)
        before=p.wildlife.water_budget
        m.interact(a,"dip_material")
        self.assertEqual(a.last_material_result,"no_effect")
        self.assertEqual(p.wildlife.water_budget,before)
        m.interact(a,"shape_material")
        self.assertEqual(a.last_material_result,"formed_cavity")
        self.assertGreater(clay.capacity_l,0.)
        self.assertFalse(a.water_fills or a.water_uses)
        p.wildlife.water_budget=0.
        m.interact(a,"dip_material")
        self.assertEqual(clay.water_l,0.)
        self.assertEqual(a.last_material_result,"no_effect")
        p.wildlife.water_budget=before
        m.interact(a,"dip_material")
        self.assertGreater(clay.water_l,0.)
        source=float(p.model.surface_water[p.wildlife.home[5]])
        a.body.position=next(c for c in a.known_cells if p.nav.sheltered(c))
        m.interact(a,"dip_material")
        self.assertEqual(float(p.model.surface_water[p.wildlife.home[5]]),source)

    def test_transfer_leak_rain_and_death_preserve_water(self):
        p=self.create()
        a,b=p.people
        m=p.materials
        bank=self.bank(p)
        a.body.position=bank
        x=m._add("gourd_husk",.35,bank)
        y=m._add("seed_shell",.20,bank)
        self.take(p,a,x)
        self.take(p,a,y)
        m.interact(a,"dip_material")
        start=x.water_l+y.water_l
        m.interact(a,"pour_material")
        self.assertAlmostEqual(x.water_l+y.water_l,start)
        self.assertGreater(y.water_l,0.)
        self.assertLessEqual(sum(v.load_kg for v in m.hands(a)),MASS_LIMIT*a.food_scale)
        with patch.object(p.weather,"atmosphere",return_value=(25.,0.,0.,(0.,0.),False)):
            m._water_cycle(3600.,3600.,p.people)
        self.assertLess(x.water_l+y.water_l,start)
        cave=next(c for c in a.known_cells if p.nav.sheltered(c))
        a.body.position=cave
        p._death(a,"thirst")
        self.assertIn("held_water_l",a.death_diagnostic)
        self.assertTrue(a.death_diagnostic["held_water_l"]>0.)
        self.assertIsNone(x.owner)
        sheltered=x.water_l+y.water_l
        with patch.object(p.weather,"atmosphere",return_value=(20.,10.,1.,(0.,0.),True)):
            m._water_cycle(7200.,3600.,p.people)
        self.assertLessEqual(x.water_l+y.water_l,sheltered)
        self.assertGreater(m.stats["water_rain_l"],0.)
        self.assertAlmostEqual(m.water_report(p.people)["balance_error_l"],0.,places=7)
        with TemporaryDirectory() as output:
            report=json.loads(p.save(output).read_text())
            self.assertEqual(report["version"],VERSION)
            self.assertEqual(len(report["thirst_death_diagnostics"]),1)
            self.assertIn("water",report)

    def test_wood_needs_sharp_edge_and_repeated_work(self):
        p=self.create()
        a=p.people[0]
        m=p.materials
        cell=self.bank(p)
        a.body.position=cell
        wood=m._add("wood",.45,cell)
        self.take(p,a,wood)
        m.interact(a,"shape_material")
        self.assertEqual(a.last_material_result,"no_effect")
        self.assertEqual(wood.capacity_l,0.)
        flint=m._add("flint",.3,cell,sharpness=.85)
        self.take(p,a,flint)
        m.interact(a,"shape_material")
        self.assertEqual(a.last_material_result,"carved_material")
        self.assertEqual(wood.capacity_l,0.)
        for _ in range(20):
            m.interact(a,"shape_material")
            if wood.capacity_l>0.:
                break
        self.assertGreater(wood.capacity_l,0.)
        self.assertAlmostEqual(wood.mass+wood.carved_kg,.45)
        self.assertGreater(m.stats["successful_tool_uses"],1)

    def test_clay_firing_requires_continuous_real_fire(self):
        p=self.create()
        a=p.people[0]
        m=p.materials
        cell=self.bank(p)
        a.body.position=cell
        clay=m._add("clay",.45,cell,wet=.05)
        self.take(p,a,clay)
        m.interact(a,"shape_material")
        m.interact(a,"put_material")
        x,y=p.nav.xy(cell)
        p.weather.fire_frame=((x,y,.8),)
        p.weather.material_fires=((x,y,.8),)
        m._fire_clay(1800.)
        self.assertFalse(clay.fired)
        self.assertEqual(clay.firing_seconds,1800.)
        p.weather.fire_frame=p.weather.material_fires=()
        m._fire_clay(30.)
        self.assertEqual(clay.firing_seconds,0.)
        p.weather.fire_frame=((x,y,.8),)
        m._fire_clay(3600.)
        self.assertTrue(clay.fired)
        self.assertEqual(m.stats["clay_fired"],1)
        self.assertLess(clay.leak_rate,.01)

    def test_urgency_and_learning_are_local(self):
        p=self.create()
        a,b=p.people
        a.body.position=self.bank(p)
        a.body.thirst=.90
        state=p._sense(a,45.,())
        self.assertEqual(p._choose(a,state),(5,1))
        m=p.materials
        item=m._add("gourd_husk",.3,a.body.position)
        self.take(p,a,item)
        m.interact(a,"dip_material")
        m.interact(a,"taste_material")
        a.body.position=next(c for c in a.known_cells if p.nav.sheltered(c))
        a.body.thirst=.90
        state=p._sense(a,0.,())
        self.assertEqual(p._choose(a,state),(TASTE_MATERIAL,1))
        self.assertFalse(b.water_fills or b.water_uses)
        self.assertEqual(a.last_mode,"urgent_water_vessel")
        self.assertEqual(p.people[0].bot.action_weights(state)[DIP_MATERIAL],0.)

    def test_nearest_bank_and_path_validation_match_reference(self):
        p=self.create()
        w=p.wildlife
        rng=np.random.default_rng(42)
        for pos in rng.uniform(-w.radius,w.radius,(100,2)):
            for sense in (14.,100.,135.):
                distances=np.linalg.norm(w.bank_points-pos,axis=1)
                expected=w.bank_points[distances.argmin()] if distances.min()<sense else None
                actual=w._nearest_bank(pos,sense)
                if expected is None:
                    self.assertIsNone(actual)
                else:
                    np.testing.assert_array_equal(expected,actual)
        paths=rng.uniform(-w.radius-5,w.radius+5,(12,8,29,2))
        aquatic=rng.random(12)<.5
        ix=np.rint((paths[...,0]+w.radius)/w.resolution).astype(int)
        iy=np.rint((paths[...,1]+w.radius)/w.resolution).astype(int)
        n=len(w.axis)
        inside=(ix>=0)&(ix<n)&(iy>=0)&(iy<n)
        ix=np.clip(ix,0,n-1)
        iy=np.clip(iy,0,n-1)
        expected=(inside&np.where(aquatic[:,None,None],w.water[iy,ix],w.land[iy,ix])).all(axis=-1)
        np.testing.assert_array_equal(expected,w._valid(paths,aquatic))

    def test_useful_memory_retains_relevant_conditions(self):
        memory=Foresight()
        context=[0]*25
        context[6]=3
        context[7]=30
        key=memory.remember(17,tuple(context),"wrapped",(0,0),1,3.,required=(1,3))
        context[6]=9
        self.assertEqual(memory.useful_practice(tuple(context),[True]*40,2),(key,"repeat",17,None))
        memory.outcome(key,True,3,useful=True)
        self.assertEqual(memory.stats["useful_reproductions"],1)


if __name__=="__main__":
    unittest.main()
