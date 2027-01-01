import json
import unittest
from collections import Counter
from tempfile import TemporaryDirectory
import numpy as np
from test_habitat import fixture
from genesis.ecosystem import Ecosystem
from genesis.local_weather import SUMMER_START
from genesis.population import Population, COMMUNITY_RADIUS, SHARE, BOND, OFFSPRING, TURN_LEFT, distance


class CommunityTests(unittest.TestCase):
    def test_population_independence_family_perception_and_balance(self):
        model=Ecosystem(fixture(),123,calendar_offset_days=SUMMER_START,habitat_radius=COMMUNITY_RADIUS)
        p=Population(model,community=True)
        people=p.people
        self.assertEqual(len(people),22)
        self.assertEqual(len({v.body.position for v in people}),22)
        self.assertTrue(all(p.nav.sheltered(v.body.position) for v in people))
        self.assertEqual(len({v.bot.seed for v in people}),22)
        self.assertEqual(len({id(v.bot.weights) for v in people}),22)
        self.assertEqual(Counter(v.sex for v in people if not v.child),{"male":10,"female":10})
        for axis in ("survival","curiosity","sexual_drive","desire_for_children","attachment"):
            self.assertEqual(Counter(getattr(v.bot.drives,axis) for v in people[:20]),{.35:5,.55:10,.75:5})
        for v in people[20:]:
            self.assertEqual(v.bot.drives.sexual_drive,0.)
            self.assertEqual(v.bot.drives.desire_for_children,0.)
            self.assertGreater(v.bot.drives.curiosity,v.base_curiosity)
            self.assertLess(v.speed,people[0].speed)
            self.assertEqual(set(v.family[:2]),{0,1})
            self.assertEqual(v.bot.action_weights(v.state)[BOND],0.)
            self.assertEqual(v.bot.action_weights(v.state)[OFFSPRING],0.)
        self.assertGreater(p.region.radius,256.)
        self.assertGreater(len(p.wildlife.food_sites),112)
        p.advance(600.)
        self.assertTrue(all(v.bot.decisions>=19 for v in people))
        a,c=people[0],people[20]
        cell=next(q for q in p.nav.plants if p._plant_stock(q)>.2)
        far=next(q for q in p.nav.plants if distance(cell,q)>100)
        for v in people:
            v.body.position=far
            v.sleep_ticks=0
            v.body.offer=0
            v.body.signaling=False
        a.body.position=c.body.position=cell
        a.carried+=p._take(cell,.18)
        before=float(a.carried.sum())
        child_before=float(c.carried.sum())
        states=[p._sense(v,45.,()) for v in people]
        self.assertEqual(a.peer_id,c.number)
        self.assertEqual(c.peer_id,a.number)
        self.assertEqual(a.bot.action_weights(states[0])[BOND],0.)
        self.assertEqual(a.bot.action_weights(states[0])[OFFSPRING],0.)
        self.assertGreater(a.bot.action_weights(states[0])[SHARE],0.)
        p.plan=tuple((SHARE if v is a else TURN_LEFT,0,v.body.position,v.body.position,state,False) for v,state in zip(people,states))
        p._complete()
        transferred=before-float(a.carried.sum())
        self.assertGreater(transferred,0.)
        self.assertAlmostEqual(float(c.carried.sum())-child_before,transferred)
        self.assertAlmostEqual(a.counters["family_food_shared_kg"],transferred)
        self.assertAlmostEqual(p.report()["food_balance_error_kg"],0.,places=8)
        c.body.position=far
        p._sense(a,45.,())
        self.assertIsNone(a.peer_id)
        self.assertIsNotNone(a.known_peer)
        self.assertNotEqual(a.known_peer,far)
        p._death(people[2],"test")
        p._begin()
        p.advance(p.end)
        self.assertFalse(people[2].body.alive)
        self.assertEqual(p.summary()["alive_count"],21)
        with TemporaryDirectory() as output:
            path=p.save(output,detailed=True)
            report=json.loads(path.read_text())
            self.assertEqual(report["founder_count"],22)
            self.assertEqual(len(list(path.parent.glob("*-world-model.json"))),22)
            self.assertEqual(report["individuals"][20]["family"],["Adam","Eva","Nia"])
