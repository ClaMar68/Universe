import unittest
from test_habitat import fixture
from genesis.ecosystem import Ecosystem
from genesis.population import Population, DAY_SECONDS, PICK_MATERIAL
from genesis.local_weather import SUMMER_START


class MaterialTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.world=fixture()

    def create(self):
        return Population(Ecosystem(self.world,calendar_offset_days=SUMMER_START))

    def test_population_herbivores_and_finite_objects(self):
        p=self.create()
        types={v["species"] for v in p.wildlife.agents if v["g"]==4}
        self.assertTrue({"deer","wild_sheep","wild_goat","wild_horse","wild_cattle"}.issubset(types))
        self.assertGreaterEqual(p.wildlife.counts()[4],5)
        self.assertTrue(all(p.nav.passable(v.cell) for v in p.materials.items.values()))
        self.assertTrue(all(not p.nav.sheltered(v.cell) for v in p.materials.items.values()))
        for kind in ("stone","flint","pyrite","grass","wood","clay","bark","fiber","leaf"):
            self.assertGreater(p.materials.stats["initial_"+kind],0)
        self.assertFalse(any(v.hands or v.wrap for v in p.people))

    def test_death_creates_finite_carcass_and_cut_hides(self):
        p=self.create()
        a=p.people[0]
        m=p.materials
        animal=dict(next(v for v in p.wildlife.agents if v["g"]==4))
        animal["pos"]=p.nav.xy(a.body.position)
        i=p.wildlife.home[4]
        before=p.model.food[8,i]
        p.wildlife._die(animal,"natural")
        carcass=next(v for v in m.ground_items(a.body.position) if v.kind=="carcass")
        self.assertAlmostEqual(before,p.model.food[8,i])
        self.assertAlmostEqual(sum(carcass.parts.values()),carcass.mass,places=7)
        mass_before=carcass.mass
        stone=m._add("flint",.3,a.body.position,sharpness=.85)
        m.interact(a,"pick_material")
        self.assertNotIn(carcass.identity,a.hands)
        m.interact(a,"pick_material")
        self.assertIn(stone.identity,a.hands)
        m.interact(a,"scrape_material")
        hide=next(v for v in m.ground_items(a.body.position) if v.kind=="hide")
        self.assertAlmostEqual(mass_before-carcass.mass,hide.mass,places=7)
        self.assertGreater(hide.area,.08)
        m.interact(a,"put_material")
        a.material_attempts[carcass.identity]=100
        a.material_attempts[stone.identity]=100
        m.interact(a,"pick_material")
        self.assertIn(hide.identity,a.hands)
        m.interact(a,"wrap_material")
        self.assertEqual(a.wrap,hide.identity)
        self.assertGreater(m.insulation(a),0.)
        p._thermal(a,0.)
        self.assertGreater(a.insulation,0.)
        p._death(a,"test")
        self.assertIsNone(hide.owner)
        self.assertFalse(a.hands)
        self.assertIsNone(a.wrap)

    def test_fracture_and_fire_need_physical_materials(self):
        p=self.create()
        a=p.people[0]
        m=p.materials
        cell=a.body.position
        stone=m._add("stone",.7,cell,wet=.05)
        flint=m._add("flint",.8,cell,wet=.05)
        m.interact(a,"pick_material")
        m.interact(a,"pick_material")
        for _ in range(25):
            m.interact(a,"strike_material")
        self.assertGreater(m.stats["flakes_created"],0)
        mass=sum(v.mass for v in m.items.values() if v.owner==a.name or v.cell==cell)
        self.assertAlmostEqual(mass,1.5,places=7)
        m.release(a)
        for v in m.ground_items(cell):
            a.material_attempts[v.identity]=100
        pyrite=m._add("pyrite",.4,cell,wet=.05)
        a.material_attempts[flint.identity]=0
        m.interact(a,"pick_material")
        m.interact(a,"pick_material")
        self.assertEqual({v.kind for v in m.hands(a)},{"flint","pyrite"})
        grass=m._add("grass",.20,cell,wet=.65,area=.25)
        for _ in range(20):
            m.interact(a,"strike_material")
        self.assertFalse(grass.burning)
        grass.wet=.06
        for _ in range(150):
            m.interact(a,"strike_material")
            if grass.burning:
                break
        self.assertTrue(grass.burning)
        before=grass.mass
        m.advance(30.,30.,p.people)
        self.assertLess(grass.mass,before)
        self.assertGreater(p.weather.exposure(*p.nav.xy(cell),True,(1.,0.))[0],0.)

    def test_decay_and_material_visibility(self):
        p=self.create()
        a,b=p.people
        m=p.materials
        item=m._add("hide",.5,a.body.position,wet=.4,area=.6)
        before=item.mass
        m.new_day(p.people)
        self.assertLess(item.mass,before)
        a.material_seen.clear()
        b.material_seen.clear()
        p._sense(a,45.,())
        self.assertIn(item.identity,a.material_seen)
        self.assertNotIn(item.identity,b.material_seen)
        self.assertTrue(p.people[0].bot.action_weights(a.state)[PICK_MATERIAL]>0.)

    def test_cold_reflex_and_warmth_is_physical(self):
        p=self.create()
        a=p.people[0]
        m=p.materials
        p.model.temperature[p.model.start]=0.
        cell=next(c for c in p.nav.plants if not p.nav.sheltered(c))
        a.body.position=cell
        p._thermal(a,3600.)
        cold=a.cold
        self.assertGreater(cold,.1)
        self.assertTrue(a.shivering)
        hide=m._add("hide",.65,cell,wet=.05,area=1.)
        m._remove_from_ground(hide)
        hide.owner=a.name
        hide.wrapped=True
        a.wrap=hide.identity
        p._thermal(a,3600.)
        self.assertLess(a.cold,cold)
        self.assertGreater(a.insulation,.6)

if __name__=="__main__":
    unittest.main()
