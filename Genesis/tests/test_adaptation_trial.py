import json
import unittest
from dataclasses import replace

from genesis.adaptation_trial import (AdaptationHabitat, AdaptationLearner, AdaptationSession,
    AdaptiveEvidence, observed_pocket, protection_assessment, PROTECTION_THRESHOLD)
from genesis.causal_trial import EPISODE_TICKS
from genesis.community_trial import GATHER
from genesis.experiment import DROP, TAKE
from genesis.fauna import SHELTER, WATER_CELL
from genesis.life_benchmark import BenchmarkPair, evaluate_pair
from genesis.planning import neighbor
from genesis.survival_trial import SurvivalHabitat
from genesis.water_trial import Vessel, VESSEL, DIP, SOURCE_ML


class AdaptationTests(unittest.TestCase):
    def setUp(self):
        self.env = AdaptationHabitat(123)
        self.env.cat.health = self.env.lion.health = 0.
        self.env.bodies[0].position = (4, 4)
        self.env.bodies[1].position = (8, 8)
        self.bot = AdaptationLearner("Adam", 123)

    def view(self, i=0):
        s = self.env.observe(i)
        return s, self.env.planning_perception(i, s)

    def test_world_unchanged_unlearned_protection(self):
        old = SurvivalHabitat(123)
        self.assertEqual(self.env.food, old.food)
        self.assertEqual(self.env.boulder.cell, old.boulder.cell)
        self.assertEqual(self.env.water_balance(), SOURCE_ML)
        _, v = self.view()
        self.assertFalse(v.protection)
        self.assertFalse(v.refuges)
        self.assertFalse(self.env.causal[1].refuge)

    def test_evidence_from_separate_episodes(self):
        e = self.env
        c = (4, 4)
        self.assertFalse(e.credit(0, c, "quiet_after_crossing", e.ticks))
        for _ in range(8):
            e.ticks += EPISODE_TICKS+1
            e.threat_episode(0)
            self.assertTrue(e.credit(0, c, "quiet_after_crossing", e.ticks))
            self.assertFalse(e.credit(0, c, "quiet_after_crossing", e.ticks+EPISODE_TICKS))
        evidence = e.causal[0].refuge[c]
        self.assertGreaterEqual(protection_assessment(c, evidence, .75, {}, ())[0], PROTECTION_THRESHOLD)
        self.assertLess(protection_assessment(c, evidence, .375, {}, ())[0], PROTECTION_THRESHOLD)
        e.learn_threat(0, "lion", c, True)
        self.assertLess(protection_assessment(c, evidence, .75, {}, ())[0], PROTECTION_THRESHOLD)
        e.learn_threat(0, "lion", c, True)
        self.assertEqual(evidence.contrary, 2)
        self.assertFalse(e.causal[1].refuge)

    def test_direct_evidence_and_wall_separated_risk(self):
        c = (4, 4)
        evidence = AdaptiveEvidence(direct_visual=2)
        self.assertGreater(protection_assessment(c, evidence, 0., {}, ())[0], PROTECTION_THRESHOLD)
        edges = (((3, 4), c), (c, (3, 4)))
        adjacent = {(3, 4): 8}
        self.assertEqual(protection_assessment(c, evidence, .5, adjacent, edges)[2], 0.)
        self.assertGreater(protection_assessment(c, evidence, .5, adjacent, ())[2], 0.)
        evidence.penetrations += 2
        evidence.contrary += 1
        self.assertLess(protection_assessment(c, evidence, .5, {}, ())[0], PROTECTION_THRESHOLD)

    def test_pocket_requires_observed_walls_and_known_cells(self):
        gate = (2, 1), (1, 1)
        cells = {(1, 1), (1, 0)}
        walls = {(c, neighbor(c, a)) for c in cells for a in range(4)
                 if neighbor(c, a) not in cells and (c, neighbor(c, a)) != gate[::-1]}
        walls |= {e[::-1] for e in walls}
        self.assertEqual(observed_pocket(gate, cells, walls), cells)
        edge = ((1, 0), (2, 0))
        walls -= {edge, edge[::-1]}
        self.assertFalse(observed_pocket(gate, cells, walls))

    def test_seen_lion_access_invalidates_protection(self):
        e = self.env
        e.bodies[0].position = (4, 4)
        e.bodies[0].heading = 2
        site = (4, 5)
        e.causal[0].evidence(site).direct_visual = 1
        e.lion.health = 1.
        e.lion.position = site
        e.observe_access(0)
        self.assertEqual(e.causal[0].refuge[site].penetrations, 1)
        e.observe_access(0)
        self.assertEqual(e.causal[0].refuge[site].penetrations, 1)
        self.assertFalse(e.causal[1].refuge)

    def test_injury_increases_route_cost_and_time(self):
        _, v = self.view()
        v = replace(v, position=(4,4), cells=frozenset(((4,4),(4,5),(4,6))),
                    walls=0, cover_edges=(), learned_obstacles=(), dangers=())
        session = AdaptationSession()
        session.perceive(v)
        normal, route = session.paths(v)[(4,6)]
        injured = replace(v, injury=1.)
        delayed, same = session.paths(injured)[(4,6)]
        self.assertEqual(route, same)
        self.assertGreater(delayed, normal)
        self.assertEqual(session.travel_ticks(injured, same), 8)

    def test_food_reserve_requires_learning_and_uses_actual_deposit(self):
        e = self.env
        c = next(iter(e.natural_capacity))
        e.bodies[0].position = c
        e.apply_object_action(0, GATHER)
        destination = min(SHELTER)
        e.bodies[0].position = destination
        state, v = self.view()
        v = replace(v, protection=((destination,.8,.7,0.,.75),), needs=(.3,.3,.4),
                    loose_eaten=1, carrying_food=1, carrying_from=c)
        self.bot.session.perceive(v)
        self.assertIsNone(self.bot.reserve_choice(state, v, self.bot.session))
        self.bot.experiences[(GATHER,0,0,0,0,0,"food_collected")] = 1
        self.bot.experiences[(DROP,0,0,0,9,0,"released")] = 1
        choice = self.bot.reserve_choice(state, v, self.bot.session)
        self.assertEqual((choice[0].cell,choice[0].action,choice[2]), (destination,DROP,"reserve_food"))
        action = self.bot.select(self.bot.session, *choice)
        e.apply_object_action(0, action)
        _, after = self.view()
        self.bot.session.transition(v, action, after)
        self.assertEqual(self.bot.session.stats["reserve_food_deposits"], 1)
        self.assertTrue(e.food_regrowth_stats()["conserved"])

    def test_water_reserve_requires_learning_and_uses_actual_deposit(self):
        e = self.env
        shell = next(o for o in e.objects.values() if isinstance(o, Vessel))
        e.bodies[0].position = shell.cell
        e.focus[0] = shell.id
        e.apply_object_action(0, TAKE)
        e.apply_object_action(0, DIP)
        destination = min(SHELTER)
        e.bodies[0].position = destination
        state, v = self.view()
        v = replace(v, protection=((destination,.8,.7,0.,.75),), needs=(.3,.3,.4))
        self.bot.session.perceive(v)
        self.assertIsNone(self.bot.reserve_choice(state, v, self.bot.session))
        for effect in ((DIP,0,0,0,VESSEL,0,"vessel_filled"),
                       (5,0,0,0,VESSEL,0,"vessel_water_drunk"),
                       (DROP,0,0,0,VESSEL,0,"released")):
            self.bot.experiences[effect] = 1
        choice = self.bot.reserve_choice(state, v, self.bot.session)
        self.assertEqual((choice[0].cell,choice[0].action,choice[2]), (destination,DROP,"reserve_water"))
        action = self.bot.select(self.bot.session, *choice)
        e.apply_object_action(0, action)
        _, after = self.view()
        self.bot.session.transition(v, action, after)
        self.assertEqual(e.shelter_water(), 500)
        self.assertEqual(self.bot.session.stats["reserve_water_deposits_ml"], 500)
        self.assertEqual(e.water_balance(), SOURCE_ML)
        self.assertIsNone(self.bot.reserve_choice(state, replace(v, needs=(.9,.8,.4)), self.bot.session))

    def test_default_and_frozen_evaluation(self):
        pair = BenchmarkPair(version=18)
        self.assertIs(type(pair.env), AdaptationHabitat)
        for _ in range(240):
            if not pair.tick():
                break
            self.assertTrue(pair.env.food_regrowth_stats()["conserved"])
            self.assertEqual(pair.env.water_balance(), SOURCE_ML)
        report = pair.env.contact_summary()
        self.assertEqual(report, json.loads(json.dumps(report, allow_nan=False)))
        bots = [s.bot for s in pair.subjects]
        before = [b.snapshot() for b in bots]
        self.assertEqual(len(evaluate_pair(bots, episodes=1)), 2)
        self.assertEqual(before, [b.snapshot() for b in bots])


if __name__ == "__main__":
    unittest.main()
