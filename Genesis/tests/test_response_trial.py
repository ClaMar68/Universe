from dataclasses import replace
from threading import Event
import unittest
from unittest.mock import patch

from genesis.background_jobs import BackgroundJobs
from genesis.defense_trial import DEFEND
from genesis.experiment import ROCK
from genesis.fauna import SHELTER
from genesis.life_benchmark import BenchmarkPair, evaluate_pair, live_observation
from genesis.response_trial import ResponseHabitat, ResponseLearner, ResponseSession
from genesis.need_trial import NeedHabitat


class ResponseTests(unittest.TestCase):
    def setUp(self):
        self.pair = BenchmarkPair(version=25)
        self.env = self.pair.env
        self.bot = self.pair.subjects[0].bot
        self.body = self.env.bodies[0]
        self.body.position = self.env.lion.position
        self.body.health = .5
        self.body.hunger = self.body.thirst = self.body.fatigue = .1
        self.env.survival[0].injury = .5

    def test_population_and_previous_version(self):
        self.assertIs(type(self.env), ResponseHabitat)
        self.assertIs(type(self.bot), ResponseLearner)
        self.assertIs(type(self.bot.session), ResponseSession)
        self.assertIsNot(self.bot.session, self.pair.subjects[1].bot.session)
        self.assertEqual(len(self.env.bodies), 2)
        self.assertEqual(live_observation(self.pair,"test")["experiment_version"], 25)
        self.assertIs(type(BenchmarkPair(version=24).env), NeedHabitat)

    def test_hourly_recovery(self):
        for slept, rate in ((False,.02),(True,.05)):
            self.body.health = self.env.survival[0].injury = .5
            for _ in range(12):
                self.env.regenerate(0,False,[0.,0.],slept)
            self.assertAlmostEqual(self.body.health,.5+rate)
            self.assertAlmostEqual(self.env.survival[0].injury,.5-rate)
        self.body.health = .999
        self.env.survival[0].injury = .001
        self.env.regenerate(0,False,[0.,0.],True)
        self.assertEqual(self.body.health,1.)
        self.assertEqual(self.env.survival[0].injury,0.)

    def test_no_recovery_during_attack_sprint_dehydration_or_death(self):
        def blocked():
            h, injury = self.body.health, self.env.survival[0].injury
            self.env.regenerate(0,False,[0.,0.],True)
            self.assertEqual((self.body.health,self.env.survival[0].injury),(h,injury))
        self.env.regenerate(0,True,[0.,0.],True)
        self.assertEqual(self.body.health,.5)
        self.body.thirst = .9
        blocked()
        self.body.thirst = .1
        self.body.hunger = .9
        blocked()
        self.body.hunger = .1
        self.env.micro_paths[0] = [(0,0)]
        blocked()
        self.env.micro_paths[0] = []
        self.body.health = 0.
        blocked()

    def test_actual_counter_contact_can_succeed_or_fail(self):
        e = self.env
        self.assertNotIn(self.body.position,SHELTER)
        e.chosen_actions[0] = DEFEND
        e.postures[0] = "defend"
        e.lion.cooldown = 0
        with patch.object(e.response_rng,"random",return_value=0.):
            e.lion_attack(self.body,0,[0.,0.])
        self.assertLess(e.lion.health,1.)
        self.assertEqual(self.body.health,.5)
        self.assertEqual(e.response_contact[0],"repelled")
        e.lion.position = self.body.position
        e.lion.cooldown = 0
        old = e.lion.health
        with patch.object(e.response_rng,"random",return_value=1.):
            e.lion_attack(self.body,0,[0.,0.])
        self.assertEqual(e.lion.health,old)
        self.assertLess(self.body.health,.5)
        self.assertEqual(e.response_contact[0],"failed")
        self.assertEqual(e.response_counters[0]["counter_attempts"],2)

    def test_no_counter_without_contact_or_voluntary_guard(self):
        e = self.env
        e.lion.cooldown = 0
        e.postures[0] = "defend"
        e.chosen_actions[0] = DEFEND
        old = e.lion.position
        e.lion.position = (old[0]+1,old[1])
        e.lion_attack(self.body,0,[0.,0.])
        self.assertEqual(e.response_counters[0]["counter_attempts"],0)
        e.lion.position = old
        e.chosen_actions[0] = 0
        e.lion_attack(self.body,0,[0.,0.])
        self.assertEqual(e.response_counters[0]["counter_attempts"],0)
        self.assertLess(self.body.health,.5)

    def test_obstruction_requires_actual_floor_objects(self):
        e = self.env
        cell = next((x,y) for x in range(e.min_cell,e.min_cell+e.size)
                    for y in range(e.min_cell,e.min_cell+e.size)
                    if not e.floor_arrangement((x,y)))
        self.assertEqual(e.floor_delay(cell),0.)
        e.add(ROCK,cell,1.,.9)
        self.assertEqual(e.floor_delay(cell),0.)
        e.add(ROCK,cell,1.,.9)
        self.assertGreater(e.floor_delay(cell),0.)
        self.assertFalse(e.can_enter_animal_cell(e.lion,cell))
        self.assertTrue(e.can_enter_animal_cell(e.lion,cell))
        self.assertEqual(e.obstruction_events["lion"],1)

    def test_tactics_learn_only_from_consequences(self):
        e = self.env
        state = e.observe(0)
        view = e.planning_perception(0,state)
        view = replace(view,awake=True,noticed_threat=view.position,contact_result=None)
        s = self.bot.session
        self.assertEqual(s.score(view,"guard"),.5)
        s.transition(view, DEFEND, replace(view,tick=view.tick+1))
        self.assertEqual(s.score(view,"guard"),.5)
        s.transition(view, DEFEND, replace(view,tick=view.tick+1,contact_result="repelled"))
        self.assertGreater(s.score(view,"guard"),.5)
        self.assertEqual(self.pair.subjects[1].bot.session.score(view,"guard"),.5)

    def test_guard_choice_when_no_escape_is_perceived(self):
        state = self.env.observe(0)
        view = self.env.planning_perception(0,state)
        view = replace(view,awake=True,noticed_threat=view.position,elevated=False,walls=15)
        self.assertEqual(self.bot.planning_action(state,view),DEFEND)
        self.assertEqual(self.bot.session.stats["response_guard_choices"],1)

    def test_obstruction_learning_deduplicates_visible_observations(self):
        state = self.env.observe(0)
        view = self.env.planning_perception(0,state)
        sample = (view.tick,"lion",view.position,2)
        view = replace(view,awake=True,observed_obstructions=(sample,))
        self.bot.session.perceive(view)
        self.bot.session.perceive(view)
        self.assertEqual(self.bot.session.obstructions["lion",view.position,2],1)
        self.assertFalse(self.pair.subjects[1].bot.session.obstructions)

    def test_cancel_evaluation(self):
        cancel = Event()
        cancel.set()
        with self.assertRaises(InterruptedError):
            evaluate_pair([s.bot for s in self.pair.subjects],episodes=1,cancel_event=cancel)


class BackgroundJobTests(unittest.TestCase):
    def test_background_result_and_cooperative_cancellation(self):
        jobs = BackgroundJobs()
        started = Event()
        def work(cancel_event):
            started.set()
            return cancel_event.wait(10)
        try:
            self.assertEqual(jobs.submit(lambda cancel_event: 42).result(3),42)
            future = jobs.submit(work)
            self.assertTrue(started.wait(3))
            self.assertFalse(future.done())
        finally:
            jobs.close()
        self.assertTrue(future.result(3))
