import json
import unittest
from datetime import timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import numpy as np
from genesis.solar import EPOCH,sun_state
from genesis.celestial import equatorial_basis,lunar_view,moonlight,star_catalogue,SYNODIC_DAYS
from genesis.observer_geometry import visual_ground,resting_heights
from genesis.localization import display,term,save_readable_reports


class Presentation114(unittest.TestCase):
    def test_sky_fixed_catalogue_and_rotating_basis(self):
        dirs,b=star_catalogue()
        self.assertEqual(len(dirs),4600)
        self.assertTrue(np.allclose(np.linalg.norm(dirs,axis=1),1.))
        self.assertTrue(np.array_equal(dirs,star_catalogue()[0]))
        basis=equatorial_basis(EPOCH,37.)
        self.assertTrue(np.allclose(basis@basis.T,np.eye(3)))
        self.assertFalse(np.allclose(basis,equatorial_basis(EPOCH+timedelta(hours=6),37.)))
        self.assertTrue(np.all((b>0)&(b<=1)))

    def test_moon_phases_and_dimming(self):
        phases=[lunar_view(EPOCH+timedelta(days=i),37.)[1] for i in range(30)]
        self.assertLess(min(phases),.02)
        self.assertGreater(max(phases),.98)
        self.assertLess(abs(phases[0]-lunar_view(EPOCH+timedelta(days=SYNODIC_DAYS),37.)[1]),.06)
        self.assertEqual(moonlight((0,0,-1),1.,-30.),0.)
        self.assertEqual(moonlight((0,0,1),1.,20.),0.)
        self.assertLess(moonlight((0,0,1),1.,-30.,1.),moonlight((0,0,1),1.,-30.,0.))
        self.assertLessEqual(moonlight((0,0,1),1.,-30.),.025)
        for i in range(24):
            date=EPOCH+timedelta(hours=i)
            direction,_=lunar_view(date,37.,sun_state(date,37.)[0])
            self.assertAlmostEqual(np.linalg.norm(direction),1.)

    def test_rendered_terrain_triangle_not_simulation_height(self):
        axis=np.arange(-300.,302.,2.)
        heights=np.zeros((len(axis),len(axis)))
        heights[301 if len(axis)>301 else 150,150]=16.
        region=SimpleNamespace(radius=300.,axis=axis,heights=heights,ground=lambda x,y:13.)
        self.assertEqual(visual_ground(region,0.,0.),13.)
        self.assertEqual(visual_ground(region,282.,0.),0.)
        heights[150,290]=4.
        self.assertEqual(visual_ground(region,280.,0.),4.)
        self.assertEqual(visual_ground(region,282.,0.),2.)

    def test_mesh_contact_and_no_unsupported_stack(self):
        items=[(1,0.,0.,0.,.20,-.10,.10),(2,0.,0.,.5,.20,.02,.12),
               (3,1.,0.,.5,.20,.02,.12)]
        heights=resting_heights(items,lambda x,y:3.)
        self.assertAlmostEqual(heights[1],3.1)
        self.assertAlmostEqual(heights[2],3.18)
        self.assertAlmostEqual(heights[3],2.98)
        self.assertAlmostEqual(resting_heights(items[1:],lambda x,y:3.)[2],2.98)

    def test_language_does_not_change_raw_identifiers(self):
        source="Day 12 | Adam | Fire: 2 human ignitions | Research: 8 repeated"
        self.assertEqual(display(source,"en"),source)
        self.assertEqual(display(source,"de"),"Tag 12 | Adam | Feuer: 2 menschliche Zündungen | Forschung: 8 wiederholt")
        self.assertEqual(term("strike_material","de"),"Material schlagen")
        self.assertEqual(term("strike_material","en"),"strike_material")

    def test_readable_reports_both_languages(self):
        report={"version":"1.14","seed":44,"day":3,"local_second":0,"development":{"alive":20,"initial_population":22},"death_diagnostics":[]}
        findings={"version":"1.14","seed":44,"distinct_observed_signatures":1,"distinct_reproduced_signatures":1,"findings":[{"action":"strike_material","materials":["flint","pyrite"],"result":"spark","observations":2,"tests":1,"successful_tests":1,"reproductions":1,"useful_reproductions":0,"first_observer":"Eva","reproducing_people":["Adam"]}]}
        original=json.dumps(findings)
        with TemporaryDirectory() as root:
            save_readable_reports(root,report,findings,"de")
            result=(Path(root)/"research_report.txt").read_text()
            self.assertIn("Material schlagen | Feuerstein, Pyrit | Funken",result)
            self.assertIn("Unterschiedliche reproduzierte Ergebnisse: 1",result)
            save_readable_reports(root,report,findings,"en")
            self.assertIn("strike_material | flint, pyrite | spark",(Path(root)/"research_report.txt").read_text())
        self.assertEqual(json.dumps(findings),original)
