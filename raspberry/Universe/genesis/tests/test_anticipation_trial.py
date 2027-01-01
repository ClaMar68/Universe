from dataclasses import replace
import json
import unittest
from unittest.mock import patch

from genesis.anticipation_trial import (AnticipationHabitat, AnticipationLearner,
    AnticipationSession, DAY_TICKS, region)
from genesis.defense_trial import VIGILANCE
from genesis.forest_trial import ForestLearner
from genesis.life_benchmark import BenchmarkPair, evaluate_pair, live_observation


class AnticipationTests(unittest.TestCase):
    def setUp(self):
        self.pair = BenchmarkPair(version=22)
        self.env = self.pair.env
        self.view = self.env.planning_perception(0, self.env.observe(0))
        self.session = AnticipationSession()

    def observation(self, tick, cell=None, sight=None, awake=True):
        return replace(self.view, tick=tick, noticed_threat=cell,
                       sighted_threat=sight, awake=awake)

    def test_population_and_private_memory(self):
        self.assertIs(type(self.env), AnticipationHabitat)
        self.assertEqual(len(self.env.bodies), 2)
        a, b = [s.bot for s in self.pair.subjects]
        self.assertIs(type(a), AnticipationLearner)
        self.assertIsNot(a.session, b.session)
        a.session.perceive(self.observation(0, (6, 6), (6, 6)))
        self.assertGreater(a.session.risk((6, 6), 0), 0)
        self.assertEqual(b.session.risk((6, 6), 0), 0)
        self.assertEqual(a.session.risk((90, 90), 0), 0)

    def test_evidence_is_deduplicated_and_needs_distinct_days(self):
        a = (6, 6)
        for t in (0, 0, 1, 2, 20, 40):
            self.session.perceive(self.observation(t, a, a))
        self.assertEqual(self.session.encounters[region(a)], 3)
        self.assertEqual(self.session.temporal_risk(region(a), 40), 0)
        self.session.perceive(self.observation(DAY_TICKS+1, a, a, awake=False))
        self.assertEqual(self.session.temporal_risk(region(a), DAY_TICKS+1), 0)
        self.session.perceive(self.observation(DAY_TICKS+2, a, a))
        self.assertGreater(self.session.temporal_risk(region(a), DAY_TICKS+2), 0)
        self.assertEqual(self.session.temporal_risk(region(a), DAY_TICKS+100), 0)

    def test_motion_requires_consecutive_visible_observations(self):
        a, b = (5, 6), (6, 6)
        for t, cell in [(0,a),(1,b),(3,a),(5,b),(6,a),(7,b),(8,a)]:
            self.session.perceive(self.observation(t, cell, cell))
        self.assertEqual(self.session.movements[region(a),region(b)], 2)
        self.assertGreater(self.session.movement_risk(region(b), 9), 0)
        self.assertEqual(self.session.movement_risk(region(b), 20), 0)
        self.session.perceive(self.observation(9, b, None))
        self.assertEqual(self.session.movements[region(a),region(b)], 2)

    def test_hidden_lion_not_revealed(self):
        body = self.env.bodies[0]
        self.env.lion.position = (self.env.min_cell, self.env.min_cell)
        self.assertNotIn(self.env.lion.position, dict(self.env.visible_cells(body.position,body.heading)[0]))
        view = self.env.planning_perception(0, self.env.observe(0))
        self.assertIsNone(view.sighted_threat)
        self.assertIsNone(view.noticed_threat)

    def test_mobility_learned_from_voluntary_steps_not_wall_reflex(self):
        before = replace(self.view, position=(0, 0), walls=0, injury=.8, elevated=False,
                         awake=True, micro_path=(), movement_limited=False)
        after = replace(before, position=(0, 0), tick=before.tick+1, movement_limited=True)
        for _ in range(6):
            self.session.transition(before, 0, after)
        self.assertAlmostEqual(self.session.mobility(before), .25)
        self.assertEqual(self.session.travel_ticks(before, (0, 0)), 8)
        self.session.transition(replace(before,walls=1), 0, after)
        self.session.transition(before, 0, replace(after,micro_path=((1,0),)))
        self.session.transition(before, 0, replace(after,movement_limited=False))
        self.assertEqual(self.session.mobility_attempts[3], 6)
        self.assertEqual(self.session.mobility(replace(before,injury=0)),1.)

    def test_path_uses_known_cells_and_learned_risk(self):
        cells = frozenset((x,y) for x in range(7) for y in range(1,5))
        v = replace(self.view, position=(0,2), cells=cells, walls=0, dangers=(),
                    protection=(), elevated=False, tick=0)
        self.session.cells = set(cells)
        baseline = self.session.paths(v)[(6,2)][1]
        self.session.encounters[(1,0)] = 20
        self.session.phase_encounters[( (1,0), 0)] = 10
        self.session.phase_days[( (1,0), 0)] = {0,1}
        alternate = self.session.paths(v)[(6,2)][1]
        self.assertGreater(len(alternate),len(baseline))
        self.assertNotIn((6,5), self.session.paths(v))

    def test_precaution_respects_urgent_needs_and_immediate_threats(self):
        bot = self.pair.subjects[0].bot
        session = bot.session
        v = replace(self.view, position=(2, 1), heading=1, needs=(.1,.1,.1),
                    fear=0., noticed_threat=None, elevated=False, protection=(), tick=0)
        session.encounters[region((3,1))] = 20
        with patch.object(ForestLearner, "planning_action", return_value=1):
            self.assertEqual(bot.planning_action(None, v), VIGILANCE)
            self.assertEqual(session.stats["anticipation_scan_decisions"],1)
            session.precaution_until = -1
            self.assertEqual(bot.planning_action(None, replace(v,needs=(.9,.1,.1))),1)
            self.assertEqual(bot.planning_action(None, replace(v,noticed_threat=(3,1))),1)

    def test_proactive_refuge_requires_learned_protection(self):
        bot = self.pair.subjects[0].bot
        session = bot.session
        v = replace(self.view, position=(4,4), heading=1, needs=(.1,.1,.1),
                    fear=0., noticed_threat=None, threat_cell=None, elevated=False,
                    cells=frozenset({(4,4),(3,4),(2,4)}), dangers=(), walls=0, tick=0,
                    protection=(((2,4),.8,.8,0.,.8),))
        session.cells.update(v.cells)
        session.encounters[region(v.position)] = 20
        with patch.object(ForestLearner, "planning_action", return_value=1):
            self.assertEqual(bot.planning_action(None, v),3)
            self.assertEqual(session.last_decision_mode,"anticipation_refuge")
            self.assertEqual(session.goal.cell,(2,4))
            session.precaution_until = -1
            self.assertEqual(bot.planning_action(None, replace(v,protection=())),1)

    def test_evaluation_does_not_change_live_memories(self):
        for _ in range(50):
            self.pair.tick()
        bots = [s.bot for s in self.pair.subjects]
        original = [bot.snapshot() for bot in bots]
        self.assertEqual(len(evaluate_pair(bots, episodes=1)), 2)
        self.assertEqual(original, [bot.snapshot() for bot in bots])
        data = live_observation(self.pair, 'example')
        self.assertEqual(data['experiment_version'],22)
        self.assertEqual(len(data['individuals']),2)
        self.assertEqual(data, json.loads(json.dumps(data,allow_nan=False)))


if __name__ == '__main__':
    unittest.main()
