import os
import sys
import unittest
from importlib.util import find_spec
from pathlib import Path
from tempfile import TemporaryDirectory
from subprocess import run
import numpy as np

from genesis.inhabitant import LocalRegion, ManualPerson, archaic_adam, archaic_eva, place_eva, eye_start, BODY_HEIGHT, BODY_RADIUS, EVA_HEIGHT, WALK_SPEED
from genesis.humans import HumanMesh
from genesis.physics import PhysicsProfile
from genesis.world import WorldSettings, generate_world, fingerprint, save_world

CONFIG=Path(__file__).resolve().parents[1]/'config'


def world_fixture():
    return generate_world(WorldSettings.load(CONFIG/'continent.json'),PhysicsProfile.load(CONFIG/'earth.json'))


class ManualWorldTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.world=world_fixture()
        cls.region=LocalRegion(cls.world)

    def test_existing_world_origin_and_repeatability(self):
        w=self.world
        before=fingerprint(w)
        r=self.region
        region=LocalRegion(w)
        i=w['meta']['start']
        self.assertEqual(r.origin_km,tuple(map(float,r.terrain.coordinates(i%r.terrain.w,i//r.terrain.w))))
        self.assertEqual(r.radius,256.)
        self.assertEqual(r.origin_elevation,w['elevation'][i])
        self.assertTrue(np.array_equal(r.heights,region.heights))
        self.assertEqual(r.obstacles,region.obstacles)
        self.assertEqual(before,fingerprint(w))
        self.assertTrue(r.can_stand(0.,0.))

    def test_ground_matches_rendered_triangles(self):
        r=self.region
        grid,colors=r.grid(r.radius,2.)
        self.assertTrue(np.allclose(grid[...,2],r.heights))
        self.assertTrue(np.all(np.isfinite(colors)))
        for x,y in ((0.,0.),(.25,.55),(-19.1,12.4),(100.2,-155.4)):
            i,j=np.floor((np.asarray((x,y))+r.radius)/2.).astype(int)
            u,v=(x-r.axis[i])/2.,(y-r.axis[j])/2.
            a,b,c,d=r.heights[j,i],r.heights[j,i+1],r.heights[j+1,i],r.heights[j+1,i+1]
            expect=(a+u*(b-a)+v*(c-a)) if u+v<=1 else d+(1-u)*(c-d)+(1-v)*(b-d)
            self.assertAlmostEqual(float(r.ground(x,y)),expect)

    def test_body_has_meter_scale_and_source_is_unchanged(self):
        old=HumanMesh.load('adam')
        model=archaic_adam()
        self.assertGreater(model.triangle_count,23000)
        self.assertTrue(np.all(model.vertices[eye_start(model):,1]>1.5))
        self.assertAlmostEqual(float(np.ptp(model.pose()[:,2])),BODY_HEIGHT,places=5)
        self.assertFalse(np.array_equal(model.vertices,old.vertices))
        self.assertFalse(np.array_equal(model.colors,old.colors))
        self.assertTrue(np.array_equal(HumanMesh.load('adam').vertices,old.vertices))
        self.assertTrue(np.isfinite(model.pose(1.2,True)).all())

    def test_eva_body_is_independent_of_lab_mesh(self):
        old=HumanMesh.load('eva')
        adam,eva=archaic_adam(),archaic_eva()
        self.assertGreater(eva.triangle_count,23000)
        self.assertAlmostEqual(float(np.ptp(eva.pose()[:,2])),EVA_HEIGHT,places=5)
        self.assertTrue(np.all(eva.vertices[eye_start(eva):,1]>1.4))
        self.assertFalse(np.array_equal(eva.vertices,adam.vertices))
        self.assertFalse(np.array_equal(eva.vertices,old.vertices))
        self.assertTrue(np.array_equal(HumanMesh.load('eva').vertices,old.vertices))
        self.assertTrue(np.isfinite(eva.pose()).all())

    def test_eva_faces_adam_and_stays_stationary(self):
        companion=place_eva(self.region)
        self.assertEqual(companion,place_eva(self.region))
        self.assertTrue(self.region.can_stand(companion.x,companion.y))
        self.assertAlmostEqual(companion.z,float(self.region.ground(companion.x,companion.y)))
        self.assertAlmostEqual(np.hypot(companion.x,companion.y),3.3)
        person=ManualPerson(self.region,heading=(companion.heading+180.)%360.,companion=companion)
        before=companion.feet
        for _ in range(50):
            person.move(1,0,.2)
        distance=np.hypot(person.x-companion.x,person.y-companion.y)
        self.assertGreaterEqual(distance,BODY_RADIUS+companion.radius-1e-8)
        self.assertLess(distance,BODY_RADIUS+companion.radius+.15)
        self.assertEqual(companion.feet,before)

    def test_no_motion_without_input_and_normalized_walking(self):
        p=ManualPerson(self.region)
        before=p.feet
        p.move(0,0,.2)
        self.assertEqual(p.feet,before)
        p.move(1,0,.2)
        self.assertAlmostEqual(p.y,WALK_SPEED*.2,places=5)
        p.move(1,1,.2)
        self.assertAlmostEqual(p.speed,WALK_SPEED,places=5)
        p.look(90,-200)
        self.assertEqual(p.pitch,-88.)
        p.move(1,0,.1)
        self.assertLess(p.x,WALK_SPEED*.2/np.sqrt(2.))
        self.assertAlmostEqual(p.feet[2],float(self.region.ground(p.x,p.y)))

    def test_obstacles_and_map_edge_are_solid(self):
        r=self.region
        self.assertFalse(r.can_stand(r.radius,0.))
        obstacle=next(o for o in r.obstacles if abs(o.x)<r.radius-2 and abs(o.y)<r.radius-2 and r.can_stand(o.x,o.y-o.radius-BODY_RADIUS-.09))
        self.assertFalse(r.can_stand(obstacle.x,obstacle.y))
        p=ManualPerson(r,obstacle.x,obstacle.y-obstacle.radius-BODY_RADIUS-.09)
        for _ in range(10):
            p.move(1,0,.2,True)
        self.assertTrue(r.can_stand(p.x,p.y))
        self.assertLess(p.y,obstacle.y-obstacle.radius)

    def test_cli_headless_does_not_replace_continent(self):
        with TemporaryDirectory() as output:
            save_world(self.world,output)
            path=Path(output)/'continent.json'
            before=path.read_bytes()
            result=run([sys.executable,'-m','genesis','--inhabitant','--no-open','--output',output],cwd=CONFIG.parent,capture_output=True,text=True,check=True)
            self.assertIn('no AI',result.stdout)
            self.assertIn('512 x 512 m',result.stdout)
            self.assertIn('Adam ',result.stdout)
            self.assertIn('/ Eva ',result.stdout)
            self.assertEqual(path.read_bytes(),before)


@unittest.skipUnless(sys.platform=='linux' and os.getenv('GENESIS_RENDER_TESTS')=='1' and find_spec('panda3d'), 'optional Linux EGL render test')
class ManualViewerTests(unittest.TestCase):
    def test_native_eyes_body_and_movement(self):
        from panda3d.core import PNMImage, loadPrcFileData
        from genesis.inhabitant_viewer import InhabitantViewer
        loadPrcFileData('','load-display p3headlessgl\nwindow-type offscreen\naudio-library-name null\nsync-video false')
        w=world_fixture()
        before=fingerprint(w)
        viewer=InhabitantViewer(w)
        try:
            self.assertEqual(viewer.mode,0)
            self.assertEqual(viewer.companion,place_eva(viewer.region))
            self.assertAlmostEqual(float(viewer.eva_actor.getH())%360,viewer.companion.heading)
            eva_position=tuple(viewer.eva_actor.getPos())
            self.assertTrue(np.allclose(eva_position,viewer.companion.feet))
            self.assertTrue(viewer.poses[0][1].isHidden())
            viewer.person.pitch=0.
            viewer._update_camera()
            self.assertAlmostEqual(viewer.camera.getZ()-viewer.person.feet[2],viewer.eyes[0][2],places=5)
            viewer.person.look(0,-80)
            viewer.person.move(1,0,.2)
            viewer._update_camera()
            self.assertGreater(viewer.person.y,0.)
            self.assertTrue(viewer.poses[viewer.frame][1].isHidden())
            for i in range(3):
                viewer.mode=i
                viewer._update_camera()
                for _ in range(3):
                    viewer.taskMgr.step()
                self.assertEqual(viewer.poses[viewer.frame][1].isHidden(),i==0)
                im=PNMImage()
                self.assertTrue(viewer.win.getScreenshot(im))
                values=[im.getGray(x,y) for x in range(60,im.getXSize()-60,40) for y in range(80,im.getYSize()-80,40)]
                self.assertGreater(max(values)-min(values),.13)
            self.assertEqual(before,fingerprint(w))
            self.assertEqual(tuple(viewer.eva_actor.getPos()),eva_position)
            self.assertFalse(viewer.eva_actor.isHidden())
        finally:
            viewer.destroy()
