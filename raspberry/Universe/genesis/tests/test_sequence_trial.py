from dataclasses import replace
import json
import unittest
from unittest.mock import patch

from genesis.anticipation_trial import AnticipationLearner, injury_band, region
from genesis.defense_trial import VIGILANCE
from genesis.experiment import TAKE, DROP
from genesis.life_benchmark import BenchmarkPair, evaluate_pair, live_observation
from genesis.sequence_trial import (SequenceHabitat, SequenceLearner, SequenceSession, WitnessedTransition,
                                    personal_context, public_context, RETRY_TICKS)


class SequenceTests(unittest.TestCase):
    def setUp(self):
        self.pair = BenchmarkPair(version=23)
        self.env = self.pair.env
        self.bot = self.pair.subjects[0].bot
        self.s = self.bot.session
        v = self.env.planning_perception(0,self.env.observe(0))
        self.v = replace(v, position=(2,2), awake=True, elevated=False, needs=(.9,.1,.1),
                         noticed_threat=None, fear=0., injury=0., micro_path=(),
                         held_id=None, held_cue="", selected_cue="object:10:intact:ground:empty",
                         selected_id=54, loose_here=True, source_reachable=False,
                         local_objects=(), witnessed_transition=None, tick=0)

    def test_population_and_separate_memory(self):
        self.assertIs(type(self.env),SequenceHabitat)
        self.assertIs(type(self.bot),SequenceLearner)
        self.assertEqual(len(self.env.bodies),2)
        self.assertIsNot(self.s,self.pair.subjects[1].bot.session)
        self.assertFalse(self.s.personal_model)
        self.assertFalse(self.s.public_model)

    def test_failures_lead_to_temporary_reconsideration(self):
        v = replace(self.v, held_id=54, held_cue="held:10:intact:ground:empty")
        for t in range(3):
            b = replace(v,tick=t)
            self.s.learn_transition(b,4,replace(b,tick=t+1,health=b.health-.01))
        self.assertTrue(self.s.blocked(replace(v,tick=3),4))
        self.assertFalse(self.s.blocked(replace(v,tick=3,held_cue="held:10:intact:ground:liquid"),4))
        self.assertFalse(self.s.blocked(replace(v,tick=3+RETRY_TICKS),4))
        self.s.learn_transition(replace(v,tick=3),4,replace(v,tick=4,needs=(.5,.1,.1)))
        self.assertFalse(self.s.blocked(replace(v,tick=4),4))

    def test_low_need_and_reflex_do_not_teach_failure(self):
        v = replace(self.v,needs=(.01,.1,.1))
        self.s.learn_transition(v,4,replace(v,tick=1))
        self.s.learn_transition(self.v,4,replace(self.v,tick=1,micro_path=((2,3),)))
        self.s.learn_transition(self.v,4,replace(self.v,tick=1,injury=.3))
        self.assertFalse(self.s.failures)

    def test_repeated_take_drop_same_object_temporarily_blocked(self):
        v=self.v
        for t in (0,2):
            b=replace(v,tick=t)
            held=replace(v,tick=t+1,held_id=54,held_cue="held:10:intact:ground:empty")
            self.s.learn_transition(b,TAKE,held)
            self.s.learn_transition(held,DROP,replace(v,tick=t+2))
        self.assertEqual(sum(self.s.cycle_counts.values()),2)
        self.assertTrue(self.s.blocked(replace(v,tick=4),TAKE))
        self.assertFalse(self.s.blocked(replace(v,tick=4,selected_id=55),TAKE))
        self.assertFalse(self.s.blocked(replace(v,tick=4,selected_cue="object:10:intact:ground:liquid"),TAKE))
        self.assertFalse(self.s.blocked(replace(v,tick=4+RETRY_TICKS),TAKE))

    def test_transport_to_new_place_not_a_cycle(self):
        v=self.v
        held=replace(v,tick=1,held_id=54,held_cue="held:10:intact:ground:empty")
        self.s.learn_transition(v,TAKE,held)
        moved=replace(held,tick=2,position=(3,2))
        self.s.learn_transition(held,1,moved)
        self.s.learn_transition(moved,DROP,replace(v,tick=3,position=(3,2)))
        self.assertFalse(self.s.cycle_counts)
        self.assertFalse(self.s.cycle_retry)

    def test_chain_learned_from_outcomes_not_preinstalled(self):
        empty=self.v
        held=replace(empty,held_id=54,held_cue="held:10:intact:ground:empty")
        self.assertIsNone(self.s.best_sequence(held))
        for t in range(3):
            self.s.learn_transition(replace(held,tick=t),DROP,replace(empty,tick=t+1))
            self.s.learn_transition(replace(empty,tick=t),4,replace(empty,tick=t+1,needs=(.45,.1,.1)))
        score, actions, _, _ = self.s.best_sequence(held)
        self.assertGreater(score,0.)
        self.assertEqual(actions,(DROP,4))
        self.assertIsNone(self.s.best_sequence(replace(held,loose_here=False)))

    def test_continuation_checks_actual_intermediate_result(self):
        empty=self.v
        held=replace(empty,held_id=54,held_cue="held:10:intact:ground:empty")
        for t in range(3):
            self.s.learn_transition(replace(held,tick=t),DROP,replace(empty,tick=t+1))
            self.s.learn_transition(replace(empty,tick=t),4,replace(empty,tick=t+1,needs=(.45,.1,.1)))
        state=self.env.observe(0)
        with patch.object(AnticipationLearner,"planning_action",return_value=DROP):
            self.assertEqual(self.bot.planning_action(state,held),DROP)
            self.assertIsNotNone(self.s.pending_sequence)
            self.assertEqual(self.bot.planning_action(state,replace(empty,tick=1)),4)
            self.assertEqual(self.s.stats["sequence_continuations"],1)
            self.assertIsNone(self.s.pending_sequence)
            self.bot.planning_action(state,held)
            self.assertIsNotNone(self.s.pending_sequence)
            self.bot.planning_action(state,replace(held,tick=1,loose_here=False))
            self.assertEqual(self.s.stats["sequence_disconfirmed_plans"],1)

    def test_repeated_disconfirmed_chain_has_context_specific_cooldown(self):
        empty=self.v
        held=replace(empty,held_id=54,held_cue="held:10:intact:ground:empty")
        for t in range(3):
            self.s.learn_transition(replace(held,tick=t),DROP,replace(empty,tick=t+1))
            self.s.learn_transition(replace(empty,tick=t),4,replace(empty,tick=t+1,needs=(.45,.1,.1)))
        key=personal_context(held),(DROP,4)
        self.s.failed_chain(key,1)
        self.s.failed_chain(key,2)
        self.assertIsNone(self.s.best_sequence(replace(held,tick=3)))
        self.assertIsNotNone(self.s.best_sequence(replace(held,tick=2+RETRY_TICKS)))
        self.assertIsNotNone(self.s.best_sequence(replace(held,tick=3,selected_id=55,selected_cue="object:1:intact:ground:solid")))

    def test_observed_transitions_are_weak_and_deduplicated(self):
        before=public_context(self.v)
        sample=WitnessedTransition(1,before,4,before,0)
        v=replace(self.v,tick=1,witnessed_transition=sample)
        self.s.perceive(v)
        self.s.perceive(v)
        self.assertEqual(self.s.public_model[before][4].witnessed,1)
        self.assertEqual(self.s.public_model[before][4].own_attempts,0)
        self.assertFalse(self.s.personal_model)
        self.s.perceive(replace(v,tick=2,witnessed_transition=sample))
        self.assertEqual(self.s.stats["sequence_witnessed_transitions"],1)
        other=self.pair.subjects[1].bot.session
        self.assertFalse(other.public_model)

    def test_peer_hidden_and_sleeping_not_observed(self):
        a,b=self.env.bodies
        a.position,b.position=(3,3),(4,3)
        a.heading=1
        self.assertIsNotNone(self.env.visible_peer_context(0))
        a.heading=3
        self.assertIsNone(self.env.visible_peer_context(0))
        a.heading=1
        a.sleeping=True
        self.assertIsNone(self.env.visible_peer_context(0))

    def test_real_visible_consumption_generates_peer_sample(self):
        a,b=self.env.bodies
        candidates=[(x,y) for x,y in self.env.food if self.env.food[x,y]
                    and (x-1,y) not in self.env.boulder_cells
                    and self.env.line_clear((x-1,y),(x,y))]
        self.assertTrue(candidates)
        x,y=candidates[-1]
        a.position,b.position=(x-1,y),(x,y)
        a.heading,b.heading=1,1
        b.hunger=.8
        self.env.step((6,4))
        self.assertEqual(self.env.contacts[1]["food_eaten"],1)
        sample=self.env.witnessed_transitions[0]
        self.assertIsNotNone(sample)
        self.assertEqual(sample.consumed,0)

    def test_injury_reassessment_needs_evidence_and_respects_urgency(self):
        view=replace(self.v,needs=(.25,.25,.25),injury=.8,position=(2,2),protection=(((2,2),.6,.0,0.,.8),))
        self.s.encounters[region((3,2))]=20
        self.s.mobility_attempts[injury_band(.8)]=18
        self.s.mobility_successes[injury_band(.8)]=2
        self.s.route=(1,1,1)
        self.s.goal=None
        with patch.object(AnticipationLearner,"planning_action",return_value=1):
            self.assertEqual(self.bot.planning_action(self.env.observe(0),view),VIGILANCE)
            self.s.route_reassessment_until=-1
            self.assertEqual(self.bot.planning_action(self.env.observe(0),replace(view,needs=(.9,.2,.2))),1)
            self.assertEqual(self.bot.planning_action(self.env.observe(0),replace(view,protection=())),1)
            self.assertEqual(self.bot.planning_action(self.env.observe(0),replace(view,noticed_threat=(3,2))),1)

    def test_frozen_evaluation_and_report(self):
        for _ in range(80):
            self.pair.tick()
        bots=[s.bot for s in self.pair.subjects]
        original=[b.snapshot() for b in bots]
        self.assertEqual(len(evaluate_pair(bots,episodes=1)),2)
        self.assertEqual(original,[b.snapshot() for b in bots])
        result=live_observation(self.pair,"test")
        self.assertEqual(result["experiment_version"],23)
        self.assertEqual(result,json.loads(json.dumps(result,allow_nan=False)))


if __name__ == "__main__":
    unittest.main()
