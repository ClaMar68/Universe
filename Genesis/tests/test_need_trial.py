from dataclasses import replace
import json
import unittest
from unittest.mock import patch

from genesis.experiment import DROP
from genesis.life_benchmark import BenchmarkPair, evaluate_pair, live_observation
from genesis.need_trial import NeedHabitat, NeedLearner, NeedSession, MISSING_CUE_RETRY
from genesis.planning import Goal
from genesis.sequence_trial import SequenceLearner


class NeedTests(unittest.TestCase):
    def setUp(self):
        self.pair = BenchmarkPair(version=24)
        self.env = self.pair.env
        self.bot = self.pair.subjects[0].bot
        self.session = self.bot.session
        self.state = self.env.observe(0)
        view = self.env.planning_perception(0,self.state)
        self.view = replace(view, position=(2,2), cells=frozenset({(2,2),(3,2)}),
                            sites=(((2,2),"water"),((3,2),"food")),
                            tags=("local","water"), local_objects=(),
                            selected_cue="", selected_id=None, held_id=None, held_cue="",
                            needs=(.90,.10,.10), awake=True, elevated=False,
                            fear=0., noticed_threat=None, threat_cell=None,
                            source_reachable=True, loose_here=False, tick=0,
                            walls=0, micro_path=(), injury=0.)

    def test_population_and_version(self):
        self.assertIs(type(self.env),NeedHabitat)
        self.assertIs(type(self.bot),NeedLearner)
        self.assertIs(type(self.session),NeedSession)
        self.assertEqual(len(self.env.bodies),2)
        self.assertIsNot(self.session,self.pair.subjects[1].bot.session)
        self.assertEqual(live_observation(self.pair,"test")["experiment_version"],24)

    def test_secondary_known_need_does_not_displace_dominant_need(self):
        self.bot.skill_trials["water",5] = 5
        self.bot.skill_success["water",5] = 5
        self.bot.skill_relief["water",5] = (0.,2.,0.)
        self.session.perceive(self.view)
        self.assertIsNone(self.bot.choose_goal(self.state,self.view,self.session,False))
        self.session.need_trials[0,"water"] = 3
        goal,route,mode = self.bot.need_choice(self.state,self.view,self.session,0)
        self.assertEqual((goal.cell,goal.action,route,mode),((3,2),4,(1,),"need_probe"))
        self.assertNotIn((0,"food"),self.session.need_relief)

    def test_unknown_cues_experiment_not_given_edibility(self):
        self.session.perceive(self.view)
        goal,route,mode = self.bot.need_choice(self.state,self.view,self.session,0)
        self.assertEqual((goal.cue,goal.action,route,mode),("water",4,(),"need_probe"))
        self.session.last_decision_mode = mode
        for t in range(3):
            before=replace(self.view,tick=t)
            self.session.transition(before,4,replace(before,tick=t+1))
        self.assertEqual(self.session.need_trials[0,"water"],3)
        self.assertEqual(self.session.need_relief[0,"water"],0)
        goal,route,mode = self.bot.need_choice(self.state,replace(self.view,tick=3),self.session,0)
        self.assertEqual((goal.cue,route),("food",(1,)))

    def test_hand_can_be_cleared_after_failed_trials(self):
        cue="held:10:intact:ground:empty"
        held=replace(self.view,held_cue=cue,held_id=49,tags=("local","water",cue))
        self.session.perceive(held)
        self.session.need_trials[0,cue]=3
        goal,route,mode=self.bot.need_choice(self.state,held,self.session,0)
        self.assertEqual((goal.action,route,mode),(DROP,(),"need_clear_hand"))

    def test_threat_and_sleep_preserve_previous_defense(self):
        for v in (replace(self.view,noticed_threat=(3,2)),replace(self.view,fear=.95),
                  replace(self.view,awake=False),replace(self.view,needs=(.9,.05,.95))):
            with patch.object(SequenceLearner,"planning_action",return_value=6) as previous:
                self.assertEqual(self.bot.planning_action(self.state,v),6)
                previous.assert_called_once()

    def test_missing_arrival_cue_is_temporarily_disconfirmed(self):
        before=replace(self.view,tags=("local",),source_reachable=False,
                       sites=(((2,2),"water"),((3,2),"water")))
        after=replace(before,position=(3,2),tick=1)
        self.session.perceive(before)
        self.session.goal=Goal((3,2),"water",4,"need_probe")
        self.session.route=(1,)
        self.session.planned_action=1
        self.session.transition(before,1,after)
        self.assertEqual(self.session.stats["need_missing_cue_arrivals"],1)
        self.assertNotIn(((3,2),"water"),self.session.verified_sites(after))
        self.assertIn(((2,2),"water"),self.session.verified_sites(after))
        self.assertIn(((3,2),"water"),self.session.verified_sites(replace(after,tick=1+MISSING_CUE_RETRY)))
        actual=replace(after,tick=2,tags=("local","water"),source_reachable=True)
        self.session.perceive(actual)
        self.assertIn(((3,2),"water"),self.session.verified_sites(actual))

    def test_conflicting_critical_needs_do_not_cancel_search(self):
        both = replace(self.view,needs=(.91,.95,.20))
        self.assertEqual(self.bot.priority(both,self.session),1)
        self.session.priority_need=0
        self.assertEqual(self.bot.priority(both,self.session),0)
        self.assertEqual(self.bot.priority(replace(both,needs=(.5,.95,.20)),self.session),1)

    def test_continue_reachable_target_without_restarting_every_tick(self):
        self.session.perceive(self.view)
        goal=Goal((3,2),"food",4,"need_probe")
        self.session.goal=goal
        self.session.route=(1,)
        self.session.last_decision_mode="need_probe"
        self.session.priority_need=0
        with patch.object(self.bot.rng,"random",return_value=.999):
            self.assertEqual(self.bot.planning_action(self.state,self.view),1)
        self.assertEqual(self.session.goal,goal)
        self.assertEqual(self.session.stats["need_target_continuations"],1)
        arrived=replace(self.view,position=(3,2),tick=1,tags=("local","food"),
                        loose_here=True,source_reachable=False)
        self.session.route=()
        with patch.object(self.bot.rng,"random",return_value=.999):
            self.assertEqual(self.bot.planning_action(self.state,arrived),4)

    def test_frozen_evaluation_and_report(self):
        for _ in range(80):
            self.pair.tick()
        bots=[s.bot for s in self.pair.subjects]
        old=[b.snapshot() for b in bots]
        self.assertEqual(len(evaluate_pair(bots,episodes=1)),2)
        self.assertEqual(old,[b.snapshot() for b in bots])
        result=live_observation(self.pair,"test")
        self.assertEqual(result,json.loads(json.dumps(result,allow_nan=False)))


if __name__ == "__main__":
    unittest.main()
