import json
import unittest
from dataclasses import replace
from unittest.mock import patch

from genesis.experiment import TAKE, INSPECT
from genesis.life_benchmark import BenchmarkPair, evaluate_pair, live_observation
from genesis.reflection_trial import Evidence, ReflectionHabitat, ReflectionLearner
from genesis.home_trial import HomeLearner
from genesis.rest_trial import REST


class ReflectionTests(unittest.TestCase):
    def setUp(self):
        self.pair = BenchmarkPair(version=28)
        self.env = self.pair.env
        self.bot = self.pair.subjects[0].bot
        self.other = self.pair.subjects[1].bot
        self.view = self.env.planning_perception(0,self.env.observe(0))

    def test_revision_and_independent_learning(self):
        self.assertIs(type(self.env),ReflectionHabitat)
        self.assertIs(type(self.bot),ReflectionLearner)
        after = replace(self.view,tick=self.view.tick+1,energy=self.view.energy+.01,
                        resting_on="ground",micro_path=())
        self.bot.record_experience(self.view,REST,after)
        self.assertEqual(self.bot.reflection_stats()["counters"]["observed_actions"],1)
        self.assertEqual(self.other.outcomes,{})
        self.assertEqual(self.other.self_state,{})
        self.assertEqual(live_observation(self.pair,"test")["schema"],"genesis-live-observation-v28")
        json.dumps(self.bot.snapshot(),allow_nan=False)

    def test_water_only_known_accessible_shore(self):
        for version in (27,28):
            pair = BenchmarkPair(version=version)
            env = pair.env
            body = env.bodies[0]
            body.position = (3,3)
            state = env.observe(0)
            body.memory.water = {(4,3),(3,5)}
            view = env.planning_perception(0,state)
            water = {c for c,t in view.sites if t == "water"}
            if version == 28:
                self.assertTrue(water)
                self.assertLessEqual(water,set(view.source_sites))
                self.assertNotIn((3,3),water)
            else:
                self.assertIn((3,3),water)

    def test_predictions_have_error_and_context(self):
        before = replace(self.view,needs=(.5,.4,.5),energy=.5)
        for i,gain in enumerate((.01,.02,.03)):
            a = replace(before,tick=i)
            b = replace(a,tick=i+1,energy=a.energy+gain,resting_on="ground",
                        needs=(.5,.4,.5-gain),micro_path=())
            self.bot.record_experience(a,REST,b)
        e = self.bot.outcomes[self.bot.context(before,REST),REST]
        self.assertEqual(e.samples,3)
        self.assertAlmostEqual(e.mean[3],.02)
        self.assertGreater(e.snapshot()["mean_absolute_prediction_error"][3],0.)
        self.assertAlmostEqual(self.bot.last_checked_prediction["expected"][3],.015)
        self.assertAlmostEqual(self.bot.last_checked_prediction["observed"][3],.03)
        different = replace(before,energy=.2)
        self.assertNotEqual(self.bot.context(before,REST),self.bot.context(different,REST))
        self.assertNotIn((self.bot.context(different,REST),REST),self.bot.outcomes)

    def test_attack_not_credited_as_action_effect(self):
        a = self.view
        b = replace(a,tick=a.tick+1,injury=a.injury+.2)
        self.bot.record_experience(a,TAKE,b)
        self.assertFalse(self.bot.outcomes)
        self.assertEqual(self.bot.reflection_counts["confounded_outcomes"],1)

    def test_rest_comparison_prefers_learned_not_fixed_surface(self):
        origin, bed = (2,2),(2,3)
        view = replace(self.view,position=origin,energy=.27,needs=(.10,.10,.73),
                       surface_cue="surface:ground",sites=((bed,"surface:bed"),),
                       awake=True,elevated=False,noticed_threat=None,fear=0.,dangers=(),
                       protection=(),occupied_surfaces=(),walls=0)
        session = self.bot.session
        paths = {origin:(0.,()),bed:(1.,(0,))}
        self.assertIsNone(self.bot.recovery("surface:bed","sleep"))
        def learn(ground_rate,bed_rate):
            self.bot.rest_evidence.clear()
            for cue,rate in (("surface:ground",ground_rate),("surface:bed",bed_rate)):
                e = Evidence()
                for _ in range(10):
                    e.add((0.,0.,rate,rate,0.),True)
                self.bot.rest_evidence[cue,"sleep"] = e
        with patch.object(session,"paths",return_value=paths), patch.object(self.bot,"safe_route",return_value=True), patch.object(session,"route_exposure",return_value=0.):
            learn(.006,.018)
            goal,route = self.bot.reflective_rest(view,session)
            self.assertEqual(goal.cell,bed)
            self.assertEqual(goal.cue,"surface:bed")
            self.assertEqual(route,(0,))
            learn(.018,.006)
            goal,route = self.bot.reflective_rest(view,session)
            self.assertEqual(goal.cell,origin)
            self.assertEqual(goal.cue,"surface:ground")
            self.assertEqual(route,())
            learn(.006,.018)
            self.assertIsNone(self.bot.reflective_rest(replace(view,occupied_surfaces=((bed,"surface:bed"),)),session))
            self.assertIsNone(self.bot.reflective_rest(replace(view,needs=(.1,.9,.73)),session))
            self.assertIsNone(self.bot.reflective_rest(replace(view,noticed_threat=(2,4)),session))

    def test_ordinary_action_not_replaced_by_rest(self):
        view = replace(self.view,energy=.32,needs=(.1,.1,.68),awake=True,
                       elevated=False,noticed_threat=None,fear=0.)
        with patch.object(HomeLearner,"planning_action",return_value=0), patch.object(self.bot,"reflective_rest") as choose:
            self.bot.session.last_decision_mode = "free"
            self.assertEqual(self.bot.planning_action(self.env.observe(0),view),0)
            choose.assert_not_called()
        with patch.object(HomeLearner,"planning_action",return_value=5), patch.object(self.bot,"reflective_rest") as choose:
            self.assertEqual(self.bot.planning_action(self.env.observe(0),view),5)
            choose.assert_not_called()

    def test_repeated_optional_experiment_reconsidered(self):
        view = replace(self.view,energy=.8,needs=(.1,.1,.2),awake=True,
                       elevated=False,noticed_threat=None,fear=0.)
        e = Evidence()
        for _ in range(6):
            e.add((0.,0.,0.,0.,0.),False)
        self.bot.outcomes[self.bot.context(view,TAKE),TAKE] = e
        self.bot.session.last_decision_mode = "free"
        with patch.object(HomeLearner,"planning_action",return_value=TAKE):
            chosen = self.bot.planning_action(self.env.observe(0),view)
        self.assertNotEqual(chosen,TAKE)
        self.assertEqual(self.bot.session.last_reflection["kind"],"experiment_reassessment")

    def test_hypotheses_distinguish_condition_not_cause(self):
        before = replace(self.view, source_reachable=False)
        after = replace(before, source_reachable=True)
        for v,changed in ((before,False),(after,True)):
            e = Evidence()
            for _ in range(8):
                e.add((0.,float(changed)*.1,0.,0.,0.),changed)
            self.bot.outcomes[self.bot.context(v,5),5] = e
        rows = self.bot.context_hypotheses()
        self.assertEqual(rows[0]["varied_observation"],"water_reachable")
        self.assertEqual(rows[0]["status"],"observed association, not established cause")

    def test_frozen_evaluation_and_serialization(self):
        for _ in range(40):
            self.pair.tick()
        bots=[s.bot for s in self.pair.subjects]
        before=[json.dumps(b.snapshot(),sort_keys=True,allow_nan=False) for b in bots]
        result=evaluate_pair(bots,episodes=1)
        self.assertEqual(len(result),2)
        self.assertEqual(before,[json.dumps(b.snapshot(),sort_keys=True,allow_nan=False) for b in bots])


if __name__ == "__main__":
    unittest.main()
