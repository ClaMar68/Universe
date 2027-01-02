import unittest
from dataclasses import replace
from math import hypot
import numpy as np
from test_habitat import fixture
from genesis.ecosystem import Ecosystem
from genesis.population import Population, COMMUNITY_RADIUS, CELL, DIRECTIONS
from genesis.local_weather import SUMMER_START
from genesis.population_hud import resident_snapshot, resident_panels, nearest_resident, ray_box_fraction
from genesis.hud_layout import fit_panel


class Population18Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.world=fixture()

    def create(self):
        return Population(Ecosystem(self.world,20334247,calendar_offset_days=SUMMER_START,habitat_radius=COMMUNITY_RADIUS),community=True)

    def test_exact_visibility_and_resources(self):
        pop=self.create()
        nav=pop.nav
        cells=[p.body.position for p in pop.people[:5]]
        cells += list(nav.plants)[:10]
        for cell in cells:
            for heading in range(4):
                for band,radius in enumerate((2.1,7.,26.)):
                    direction=np.array(DIRECTIONS[heading])
                    choose=(nav.offset_range<=radius)&((nav.offsets@direction*CELL>=nav.offset_range*.44)|(nav.offset_range<=2.1))
                    offsets=nav.offsets[choose]
                    rays=nav.rays[choose]+np.array(nav.indices(cell))
                    valid=((rays>=0)&(rays<=2*nav.r)).all(axis=(1,2))
                    rays=np.clip(rays,0,2*nav.r)
                    clear=~nav.opaque[rays[:,:,1],rays[:,:,0]].any(axis=1)
                    points=offsets[clear&valid]+np.asarray(cell)
                    reference=frozenset((int(a),int(b)) for a,b in points if nav.passable((int(a),int(b))))
                    actual=nav.visible(cell,heading,band)
                    self.assertEqual(actual,reference)
                    w,s,f=nav.visible_resources(cell,heading,band)
                    self.assertEqual(w,{c for c in reference if nav.drinkable(c)})
                    self.assertEqual(s,{c for c in reference if nav.sheltered(c)})
                    self.assertEqual(f,{c for c in reference if c in nav.plants})

    def test_live_resident_panels_and_death(self):
        pop=self.create()
        pop.advance(300.)
        frames=pop.frame()
        a,b=pop.people[:2]
        details=resident_snapshot(pop,a)
        left,right=resident_panels(frames[0],details)
        self.assertIn("Adam",left)
        self.assertIn("Hunger",left)
        self.assertIn("Water cue",left)
        self.assertIn("INDIVIDUAL LEARNING",right)
        self.assertIn("Research tests",right)
        german_left,german_right=resident_panels(frames[0],details,"de")
        self.assertIn("Gesundheit",german_left)
        self.assertIn("Wasserhinweis",german_left)
        self.assertIn("INDIVIDUELLES LERNEN",german_right)
        self.assertIn("Forschungsversuche",german_right)
        self.assertIn("Eva",resident_panels(frames[1],resident_snapshot(pop,b))[0])
        self.assertEqual(details["research"]["intentional_tests"],a.inquiry.stats["intentional_tests"])
        pop._death(a,"test")
        frame=pop.frame()[0]
        self.assertIn("DECEASED (test)",resident_panels(frame,resident_snapshot(pop,a))[0])
        for panel,top in ((left,.47),(right,.135)):
            fitted,scale=fit_panel(panel,16/9,top=top,bottom=.15,columns=66)
            self.assertLessEqual(len(fitted.splitlines())*1.22*scale,2-top-.15+1e-10)

    def test_nearest_visible_pick(self):
        lower=(-.3,-.3,0.)
        upper=(.3,.3,1.8)
        front=(5,(0.,-2.,1.),(0.,8.,1.),lower,upper)
        back=(3,(0.,-4.,1.),(0.,6.,1.),lower,upper)
        miss=(0,(3.,-2.,1.),(3.,8.,1.),lower,upper)
        self.assertEqual(nearest_resident([back,miss,front]),5)
        self.assertIsNone(nearest_resident([miss]))
        self.assertIsNone(ray_box_fraction((0.,2.,1.),(0.,8.,1.),lower,upper))
        self.assertEqual(ray_box_fraction((0.,0.,1.),(0.,8.,1.),lower,upper),0.)


if __name__=="__main__":
    unittest.main()
