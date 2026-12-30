import json
import unittest
from collections import Counter
from dataclasses import replace
from unittest.mock import patch

from genesis.affect_trial import AffectHabitat, AffectLearner
from genesis.community_trial import GATHER
from genesis.experiment import DROP
from genesis.life_benchmark import BenchmarkPair, evaluate_pair, live_observation
from genesis.planning import Goal
from genesis.rest_trial import REST


class AffectTests(unittest.TestCase):
    def setUp(self):
        self.pair = BenchmarkPair(version=30)
        self.env = self.pair.env
        self.bot = self.pair.subjects[0].bot
        self.session = self.bot.session
        self.view = self.env.planning_perception(0,self.env.observe(0))

    def test_version_and_finite_table_stock(self):
        self.assertIs(type(self.env),AffectHabitat)
        self.assertIs(type(self.bot),AffectLearner)
        for version in (29,30):
            e=BenchmarkPair(version=version).env
            table=e.table_supply
            initial=table.portions
            e.contacts[0]["food_eaten"] += initial
            table.portions=0
            cell=next(iter(e.natural_capacity))
            e.food[cell]-=1
            e.natural_food[cell]-=1
            e.contacts[0]["food_eaten"]+=1
            e.ticks=2016
            e.regrow_food()
            self.assertEqual(e.natural_food[cell],e.natural_capacity[cell])
            self.assertEqual(table.portions,initial if version == 29 else 0)
            self.assertTrue(e.food_regrowth_stats()["conserved"])
            e.regrow_food()
            self.assertEqual(e.regrowth_cycles,1)
        self.assertEqual(live_observation(self.pair,"test")["schema"],"genesis-live-observation-v30")

    def test_expectation_without_contact_and_independent_learning(self):
        s=self.session
        cell=self.view.position
        v=replace(self.view,tick=1,noticed_threat=None,sighted_threat=None,
                  fear=0.,dangers=(),protection=(),cover_scores=(),companion_position=None)
        s.perceive(v)
        self.assertEqual(s.anticipated,0.)
        event=replace(v,tick=2,noticed_threat=cell,sighted_threat=cell,fear=.9)
        s.perceive(event)
        s.transition(v,REST,replace(event,injury=.2,health=.78))
        unseen=replace(v,tick=3)
        s.perceive(unseen)
        self.assertGreater(s.anticipated,0.)
        prior=s.anticipated
        s.perceive(replace(unseen,tick=4))
        self.assertLessEqual(s.anticipated,prior)
        self.assertEqual(s.acute,0.)
        self.assertGreater(s.stats["affect_anticipation_without_contact_ticks"],0)
        self.assertFalse(self.pair.subjects[1].bot.session.exposure)
        danger=s.risk(cell,300)
        for tick in range(12,420,9):
            b=replace(v,tick=tick)
            a=replace(v,tick=tick+1)
            s.transition(b,REST,a)
            s.perceive(a)
        self.assertGreater(s.security_at(cell),.5)
        self.assertLess(s.risk(cell,420),danger)
        self.assertGreater(s.stats["affect_relief_observations"],0)

    def test_social_safety_is_not_preprogrammed(self):
        s=self.session
        v=replace(self.view,companion_position=(2,2))
        band=s.context_at(v.position)
        self.assertEqual(s.social_safety_adjustment(v),0.)
        s.social_contexts[(band,True)]=Counter(calm=12,danger=1)
        s.social_contexts[(band,False)]=Counter(calm=3,danger=10)
        self.assertGreater(s.social_safety_adjustment(v),0.)
        s.social_contexts[(band,True)]=Counter(calm=1,danger=12)
        self.assertLess(s.social_safety_adjustment(v),0.)
        self.assertEqual(s.social_safety_adjustment(replace(v,companion_position=None)),0.)

    def test_actual_outcomes_not_inferred_from_untaken_actions(self):
        s=self.session
        v=replace(self.view,tick=1,needs=(.5,.4,.3),health=1.,injury=0.,awake=True)
        s.transition(v,4,replace(v,tick=2,needs=(.2,.4,.3)))
        self.assertAlmostEqual(s.mean_relief(0),.3)
        s.transition(v,4,replace(v,tick=2,needs=(.1,.4,.3),injury=.5,health=.5))
        self.assertAlmostEqual(s.mean_relief(0),.3)
        self.assertEqual(s.injury_samples,1)
        s.transition(v,5,replace(v,tick=2,needs=(.5,.1,.3),micro_path=((3,2),)))
        self.assertEqual(s.mean_relief(1),0.)

    def test_counterfactual_compares_needs_and_risk(self):
        b,s=self.bot,self.session
        origin,target=(3,3),(3,2)
        b.rates=[.002,.002,.001]
        b.rate_samples=[10]*3
        s.consumption={0:(3,.9)}
        s.site_encounters[target]=3
        s.injury_samples=3
        s.injury_cost=.22
        s.safety=.85
        s.anticipated=.5
        v=replace(self.view,tick=30,position=origin,needs=(.60,.1,.1),awake=True,
                  noticed_threat=None,fear=0.,dangers=(),protection=())
        goal=Goal(target,"food",4,"learned")
        paths={origin:(0.,()),target:(1.,(0,))}
        with patch.object(s,"paths",return_value=paths),patch.object(b,"choose_goal",return_value=(1.,goal,(0,))),patch.object(b,"safe_route",return_value=True),patch.object(s,"route_exposure",return_value=.1),patch.object(s,"perceived_risk",side_effect=lambda view,c: .08):
            choice=b.compare_consequences(self.env.observe(0),v,s)
            self.assertIsNotNone(choice)
            self.assertEqual(choice[0].action,4)
            self.assertTrue(s.last_comparison["applied"])
            self.assertGreater(s.last_comparison["wait"]["expected_needs"][0],s.last_comparison["preferred"]["expected_needs"][0])
            self.assertGreater(s.last_comparison["wait"]["score"],s.last_comparison["preferred"]["score"])
        with patch.object(s,"paths",return_value=paths),patch.object(b,"choose_goal",return_value=(1.,goal,(0,))),patch.object(b,"safe_route",return_value=True),patch.object(s,"route_exposure",return_value=.95),patch.object(s,"perceived_risk",side_effect=lambda view,c: .95 if c == target else .01):
            choice=b.compare_consequences(self.env.observe(0),v,s)
            self.assertIsNotNone(choice)
            self.assertEqual(choice[2],"affect_wait")
            self.assertGreater(s.last_comparison["alternatives"][1]["estimated_health_loss"],s.last_comparison["wait"]["estimated_health_loss"])

    def test_food_transfer_requires_learned_effects_and_verifies_deposit(self):
        b,s=self.bot,self.session
        source,cache=(4,2),(3,2)
        v=replace(self.view,tick=100,position=source,needs=(.35,.15,.1),energy=.9,
                  carrying_food=0,held_cue="",piles=((source,3,100),(cache,0,100)),
                  noticed_threat=None,fear=0.,protection=((cache,.8,.8,0.,.9),))
        b.rates=[.002,.001,.001]
        b.rate_samples=[10]*3
        s.consumption={0:(3,.9)}
        s.site_encounters[source]=3
        state=list(self.env.observe(0))
        state[23]=0
        self.assertIsNone(b.food_plan(state,v,s))
        paths={source:{source:(0.,()),cache:(2.,(3,))},cache:{cache:(0.,()),source:(2.,(1,))}}
        with patch.object(b,"knows_storage_actions",return_value=True),patch.object(b,"planning_horizon",return_value=120),patch.object(b,"suitable_caches",return_value=[(.8,cache,.8)]),patch.object(s,"paths",side_effect=lambda view:paths[view.position]),patch.object(b,"safe_route",return_value=True),patch.object(s,"perceived_risk",side_effect=lambda view,c: .7 if c == source else .05):
            s.food_trip=b.food_plan(state,v,s)
            self.assertIsNotNone(s.food_trip)
            self.assertEqual(s.food_trip["cache"],cache)
            goal,route=b.continue_food(v,s)
            self.assertEqual((goal.action,route),(GATHER,()))
            carried=replace(v,tick=101,carrying_food=1,held_cue="held:food",carrying_from=source)
            goal,route=b.continue_food(carried,s)
            self.assertEqual(goal.action,DROP)
            before=replace(carried,tick=103,position=cache)
            after=replace(before,tick=104,carrying_food=0,held_cue="",piles=((source,2,104),(cache,1,104)))
            s.last_decision_mode="affect_food"
            s.transition(before,DROP,after)
            self.assertIsNone(s.food_trip)
            self.assertEqual(s.stats["affect_food_portions_confirmed"],1)

    def test_frozen_evaluation_and_report(self):
        for _ in range(30):
            self.pair.tick()
        bots=[s.bot for s in self.pair.subjects]
        before=[json.dumps(b.snapshot(),sort_keys=True,allow_nan=False) for b in bots]
        result=evaluate_pair(bots,episodes=1)
        self.assertEqual(len(result),2)
        self.assertEqual(before,[json.dumps(b.snapshot(),sort_keys=True,allow_nan=False) for b in bots])
        self.assertIn("affect",live_observation(self.pair,"test")["individuals"][0])


if __name__ == "__main__":
    unittest.main()
