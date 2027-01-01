import json
import unittest
from dataclasses import replace
from unittest.mock import patch

from genesis.discovery import WATCH_PEER
from genesis.learning import ORIENT, SIGNAL
from genesis.life_benchmark import BenchmarkPair, evaluate_pair, live_observation
from genesis.planning import Goal
from genesis.rest_trial import REST
from genesis.sequence_trial import public_context, WitnessedTransition
from genesis.social_trial import SocialHabitat, SocialLearner


class SocialTests(unittest.TestCase):
    def setUp(self):
        self.pair = BenchmarkPair(version=31)
        self.env = self.pair.env
        self.bot = self.pair.subjects[0].bot
        self.session = self.bot.session
        self.state = self.env.observe(0)
        self.view = replace(self.env.planning_perception(0,self.state),tick=30,awake=True,
                            needs=(.4,.3,.2),energy=.8,fear=0.,noticed_threat=None,
                            micro_path=(),injury=0.,health=1.,loose_here=True,held_cue="",
                            companion_position=(1,1),peer_attentive=True,heard_signal=False)

    def test_version_and_group_measurement(self):
        self.assertIs(type(self.env),SocialHabitat)
        self.assertIs(type(self.bot),SocialLearner)
        self.env.step((REST,REST))
        self.assertEqual(self.env.contact_summary()["social_group_observer"]["both_alive_ticks"],1)
        self.assertEqual(live_observation(self.pair,"test")["schema"],"genesis-live-observation-v31")

    def test_own_experience_required_for_invitation(self):
        s,b,v = self.session,self.bot,self.view
        self.assertFalse(b.showable(v,s))
        s.transition(v,4,replace(v,tick=31,needs=(.1,.3,.2)))
        self.assertIn(4,b.showable(v,s))
        self.assertFalse(self.pair.subjects[1].bot.session.own_skills)
        with patch.object(b.rng,"random",return_value=0.):
            self.assertEqual(b.social_choice(self.state,v,s,b.rng),(SIGNAL,"social_invite"))
            self.assertEqual(b.social_choice(self.state,replace(v,tick=31,peer_attentive=False),s,b.rng),(REST,"social_wait_attention"))
            self.assertEqual(b.social_choice(self.state,replace(v,tick=32),s,b.rng),(4,"social_demonstrate"))
        s.last_decision_mode="social_demonstrate"
        s.transition(replace(v,tick=32),4,replace(v,tick=33,needs=(.1,.3,.2)))
        self.assertEqual(s.stats["social_successful_demonstrations"],1)
        self.assertEqual(s.stats["social_demonstrated_to_attentive_peer"],1)
        other=self.pair.subjects[1].bot.session
        self.assertFalse(other.own_skills)
        self.assertFalse(other.peer_skills)

    def test_invitation_may_be_ignored_and_danger_interrupts(self):
        b,s,v=self.bot,self.session,self.view
        signal=replace(v,heard_signal=True,companion_position=None)
        with patch.object(b.rng,"random",return_value=.999):
            self.assertIsNone(b.social_choice(self.state,signal,s,b.rng))
        with patch.object(b.rng,"random",return_value=0.):
            self.assertIsNone(b.social_choice(self.state,replace(signal,needs=(.9,.3,.2)),s,b.rng))
            self.assertEqual(b.social_choice(self.state,signal,s,b.rng),(ORIENT,"social_attend"))
        s.demonstration=(4,public_context(v),v.tick+3)
        self.assertIsNone(b.social_choice(self.state,replace(v,noticed_threat=(0,1),fear=.9),s,b.rng))
        self.assertIsNone(s.demonstration)

    def test_witness_is_not_own_knowledge(self):
        s,v=self.session,self.view
        s.attending_until=v.tick+4
        sample=WitnessedTransition(v.tick,public_context(v),4,public_context(v),0)
        s.perceive(replace(v,witnessed_transition=sample))
        self.assertEqual(s.stats["social_invited_observations"],1)
        self.assertEqual(s.peer_skills[(4,public_context(v))],1)
        self.assertFalse(s.own_skills)
        s.transition(replace(v,tick=31),4,replace(v,tick=32,needs=(.1,.3,.2)))
        self.assertEqual(s.stats["social_observed_then_reproduced"],1)

    def test_signal_is_perceptual_and_no_thoughts_transferred(self):
        env=self.env
        env.bodies[0].position=env.bodies[1].position
        env.step((SIGNAL,REST))
        recv=env.planning_perception(1,env.observe(1))
        self.assertTrue(recv.heard_signal)
        self.assertFalse(self.pair.subjects[1].bot.session.peer_skills)
        env.step((REST,REST))
        recv=env.planning_perception(1,env.observe(1))
        self.assertFalse(recv.heard_signal)

    def test_rest_competes_with_food_and_urgent_thirst(self):
        s,b=self.session,self.bot
        origin,target=(3,3),(3,2)
        b.rates=[.002,.003,.004]
        b.rate_samples=[10]*3
        s.consumption={0:(3,.9),1:(3,1.8)}
        s.recovery_samples[("surface:bed",False)]=(5,.075)
        s.movement_cost=.02
        s.stationary_cost=.004
        v=replace(self.view,position=origin,surface_cue="surface:bed",sites=(),occupied_surfaces=(),
                  needs=(.35,.2,.77),energy=.23)
        paths={origin:(0.,()),target:(1.,(0,))}
        def food_water(state,view,session,training,action_filter):
            a=action_filter[0]
            return 1.,Goal(target,"food" if a==4 else "water",a,"learned"),(0,)
        with patch.object(s,"paths",return_value=paths),patch.object(b,"choose_goal",side_effect=food_water),patch.object(b,"safe_route",return_value=True),patch.object(s,"route_exposure",return_value=0.),patch.object(s,"perceived_risk",return_value=0.):
            choice=b.compare_consequences(self.state,v,s)
            self.assertIsNotNone(choice)
            self.assertEqual(choice[0].action,REST)
            alt=next(a for a in s.last_comparison["alternatives"] if a["kind"]=="need")
            self.assertGreater(alt["expected_needs"][2],s.last_comparison["wait"]["expected_needs"][2])
            choice=b.compare_consequences(self.state,replace(v,needs=(.25,.95,.50),energy=.50),s)
            self.assertIsNotNone(choice)
            self.assertEqual(choice[0].action,5)

    def test_reunion_needs_recent_perceived_position(self):
        b,s,v=self.bot,self.session,self.view
        target=(v.position[0],v.position[1]-1)
        visible=replace(v,companion_position=target,attachment_need=.9)
        s.perceive(visible)
        unseen=replace(visible,tick=31,companion_position=None)
        with patch.object(b.rng,"random",return_value=0.),patch.object(s,"paths",return_value={target:(1.,(0,))}),patch.object(b,"safe_route",return_value=True),patch.object(s,"route_exposure",return_value=0.):
            self.assertEqual(b.reunion_choice(unseen,s,b.rng)[0].cell,target)
            self.assertIsNone(b.reunion_choice(replace(unseen,tick=100),s,b.rng))

    def test_real_signal_and_visible_resource_demonstration(self):
        env=self.env
        teacher,student=[item.bot for item in self.pair.subjects]
        for body in env.bodies:
            body.position=env.table_supply.cell
            body.hunger=.50
            body.thirst=.20
            body.fatigue=.20
        def view(i):
            return env.planning_perception(i,env.observe(i))
        before=view(0)
        env.step((4,REST))
        teacher.session.transition(before,4,view(0))
        env.bodies[0].hunger=.50
        student.session.perceive(view(1))
        with patch.object(teacher.rng,"random",return_value=0.),patch.object(student.rng,"random",return_value=0.):
            a=teacher.social_choice(env.observe(0),view(0),teacher.session,teacher.rng)
            self.assertEqual(a,(SIGNAL,"social_invite"))
            env.step((a[0],REST))
            self.assertTrue(view(1).heard_signal)
            b=student.social_choice(env.observe(1),view(1),student.session,student.rng)
            self.assertEqual(b,(WATCH_PEER,"social_attend"))
            before=view(0)
            a=teacher.social_choice(env.observe(0),before,teacher.session,teacher.rng)
            self.assertEqual(a,(4,"social_demonstrate"))
            teacher.session.last_decision_mode=a[1]
            env.step((a[0],b[0]))
            teacher.session.transition(before,a[0],view(0))
            student.session.perceive(view(1))
        self.assertEqual(teacher.session.stats["social_successful_demonstrations"],1)
        self.assertEqual(student.session.stats["social_invited_observations"],1)
        self.assertFalse(student.session.own_skills)
        before=view(1)
        env.step((REST,4))
        student.session.transition(before,4,view(1))
        self.assertEqual(student.session.stats["social_observed_then_reproduced"],1)

    def test_evaluation_does_not_change_trained_models(self):
        for _ in range(30):
            self.pair.tick()
        bots=[s.bot for s in self.pair.subjects]
        before=[json.dumps(b.snapshot(),sort_keys=True,allow_nan=False) for b in bots]
        self.assertEqual(len(evaluate_pair(bots,episodes=1)),2)
        self.assertEqual(before,[json.dumps(b.snapshot(),sort_keys=True,allow_nan=False) for b in bots])


if __name__ == "__main__":
    unittest.main()
