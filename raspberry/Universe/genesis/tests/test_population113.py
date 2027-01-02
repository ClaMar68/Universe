import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
import numpy as np

from genesis.cognition import Cognition
from genesis.foresight import Foresight, PRACTICE_LIMIT
from genesis.ecosystem import Ecosystem
from genesis.local_weather import SUMMER_START
from genesis.population import Population, SIGNAL, WATCH, WRAP_MATERIAL, CATCH
from genesis.inquiry import InquiryMemory, Study, NO_EFFECT
from test_habitat import fixture


class CognitionTests(unittest.TestCase):
    def test_self_efficacy_progress_and_no_repetition_bonus(self):
        a,b=Cognition(),Cognition()
        ctx=(0,)*29
        key=(7,("material",))
        self.assertEqual(a.confidence(7),.5)
        for t in (1,2):
            reward=a.record(7,key[1],"changed",ctx,(0,0),t,meaningful=True,focus_allowed=True)
            self.assertGreater(reward,0.)
        self.assertGreater(a.confidence(7),.5)
        self.assertEqual(a.stats["confirmed_successes"],1)
        self.assertEqual(b.confidence(7),.5)
        for t in range(3,30):
            self.assertEqual(a.record(7,key[1],"changed",ctx,(0,0),t,meaningful=True),0.)
        self.assertEqual(a.stats["confirmed_successes"],1)
        self.assertEqual(a.stats["discovery_successes"],1)
        for t in range(30,40):
            a.record(7,key[1],NO_EFFECT,ctx,(0,0),t,meaningful=True,expected="changed")
        self.assertLess(a.confidence(7),.5)
        self.assertGreater(a.frustration,0.)
        self.assertFalse(b.skills)

    def test_individual_persistence_and_deferred_research(self):
        low,high=Cognition(),Cognition()
        low.persistence=.2
        high.persistence=.9
        self.assertLess(low.test_limit(),high.test_limit())
        q=InquiryMemory()
        for t in (1,2):
            q.record(1,(0,),NO_EFFECT,(0,0),t)
        q.record(1,(0,),NO_EFFECT,(0,0),3,study=Study("test",1,1),test_limit=1,retry_delay=15)
        self.assertEqual(q.questions[1].next_test,18)
        self.assertIsNone(q.propose((0,),[False,True],(0,0),4))

    def test_trends_need_repeated_comparable_personal_observations(self):
        a=Cognition()
        needs=(.1,.1,.1,.1,.1)
        a.observe_environment(1,(0,0),True,18.,8,10,.1)
        a.observe_environment(2881,(0,0),True,15.,6,10,.1)
        self.assertEqual(a.anticipate(needs,needs),needs)
        a.observe_environment(5761,(0,0),True,12.,3,10,.1)
        forecast=a.anticipate(needs,needs)
        self.assertGreater(forecast[0],needs[0])
        self.assertGreater(forecast[3],needs[3])
        self.assertEqual(forecast[1],needs[1])
        self.assertEqual(Cognition().anticipate(needs,needs),needs)
        a.advance(12000)
        self.assertEqual(a.anticipate(needs,needs),needs)

    @staticmethod
    def context(local=0,first=0,second=0,wrap=0):
        c=[0]*29
        c[6:10]=local,first,second,wrap
        return tuple(c)

    def test_multi_action_preparation_from_observed_transitions(self):
        f=Foresight()
        start=self.context(local=1)
        middle=self.context(local=2,first=1)
        end=self.context(first=3)
        f.remember(8,end,"effect",(5,5),1,heat_gain=3.)
        allowed=[True]*10
        f.observe_transition(1,start,middle)
        f.observe_transition(2,middle,end)
        self.assertEqual(f.useful_practice(start,allowed,3)[1:3],("prepare",1))
        self.assertEqual(f.stats["multi_step_plans"],1)
        allowed[1]=False
        self.assertEqual(f.useful_practice(start,allowed,4)[1],"seek")
        allowed[1]=True
        self.assertEqual(f.useful_practice(middle,allowed,5)[1:3],("prepare",2))
        self.assertEqual(f.useful_practice(end,allowed,6)[1:3],("repeat",8))

    def test_durable_useful_memory_survives_other_observations(self):
        f=Foresight()
        ctx=self.context(first=9)
        key=f.remember(7,ctx,"useful",(0,0),1,heat_gain=3.)
        f.remember(7,ctx,"useful",(0,0),2,heat_gain=3.)
        self.assertIn(key,f.consolidated)
        for i in range(PRACTICE_LIMIT+20):
            f.remember(6,self.context(first=i+20),"other",(0,0),3+i)
        self.assertIsNotNone(f.practice(key))
        f.attempt(key,"repeat",100)
        self.assertEqual(f.stats["durable_recalls"],1)
        self.assertLessEqual(len(f.practices),PRACTICE_LIMIT)


class Population113Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.world=fixture()

    def create(self):
        return Population(Ecosystem(self.world,20334247,calendar_offset_days=SUMMER_START))

    def test_joint_inquiry_requires_signal_and_actual_observed_result(self):
        p=self.create()
        a,b=p.people
        b.body.position=a.body.position
        sa=p._sense(a,45.,())
        sb=p._sense(b,45.,())
        a.cognition.record(WRAP_MATERIAL,("hide",),"wrapped",a.inquiry_context,a.body.position,1,meaningful=True,focus_allowed=True)
        a.cognition.offer=(b.number,1,a.cognition.focus)
        p.ticks=2
        b.last_mode="accept_discovery"
        p._resolve_joint_inquiries([WATCH,WATCH],[b.number,a.number],[sa[7:10],sb[7:10]])
        self.assertIsNone(b.cognition.joint)
        p._resolve_joint_inquiries([WATCH,SIGNAL],[b.number,a.number],[sa[7:10],sb[7:10]])
        self.assertIs(a.cognition.joint,b.cognition.joint)
        self.assertFalse(b.inquiry.evidence)
        a.last_mode="demonstrate_discovery"
        p._joint_observation(b,a,WRAP_MATERIAL,NO_EFFECT,("hide",))
        p._joint_observation(b,a,WRAP_MATERIAL,"wrapped",("leaf",))
        self.assertFalse(b.cognition.joint.demonstrated)
        p._joint_observation(b,a,WRAP_MATERIAL,"wrapped",("hide",))
        self.assertTrue(b.cognition.joint.demonstrated)
        self.assertFalse(b.inquiry.evidence)
        self.assertEqual(b.inquiry.questions[WRAP_MATERIAL].expected,"wrapped")
        b.last_mode="joint_reproduce"
        p._joint_observation(a,b,WRAP_MATERIAL,"wrapped",("hide",))
        self.assertTrue(a.cognition.joint.completed)
        self.assertEqual(b.cognition.stats["joint_reproductions"],1)
        p._joint_observation(a,b,WRAP_MATERIAL,"wrapped",("hide",))
        self.assertEqual(b.cognition.stats["joint_reproductions"],1)

    def test_directed_visible_signal_prioritizes_actual_sender(self):
        p=Population(Ecosystem(self.world,20334247,calendar_offset_days=SUMMER_START),community=True)
        recipient,regular,teacher=p.people[:3]
        for a in (regular,teacher):
            a.body.position=recipient.body.position
        p._sense(recipient,45.,())
        self.assertNotEqual(recipient.peer_id,teacher.number)
        teacher.cognition.record(WRAP_MATERIAL,("hide",),"wrapped",teacher.inquiry_context,teacher.body.position,0,meaningful=True,focus_allowed=True)
        teacher.cognition.offer=(recipient.number,0,teacher.cognition.focus)
        teacher.body.signaling=True
        p._sense(recipient,45.,())
        self.assertEqual(recipient.peer_id,teacher.number)
        teacher.body.signaling=False
        p._sense(recipient,45.,())
        self.assertNotEqual(recipient.peer_id,teacher.number)

    def test_capture_is_local_finite_single_and_not_food_knowledge(self):
        p=self.create()
        a=p.people[0]
        w=p.wildlife
        i=next(i for i,v in enumerate(w.agents) if v["g"]==2)
        prey=w.agents[i]
        identity=prey["id"]
        position=np.array(p.nav.xy(a.body.position))
        start,end,heading,actions,food,patch,duration=w.plan
        start[i]=end[i]=position
        before=len(w.agents)
        gained=p.materials.stats["carcass_kg_added"]
        self.assertFalse(w.human_capture(identity,0.,position+100.,1.,0.,lambda pos:True))
        self.assertFalse(w.human_capture(identity,0.,position,1.,0.,lambda pos:False))
        self.assertTrue(w.human_capture(identity,0.,position,1.,0.,lambda pos:True))
        self.assertFalse(w.human_capture(identity,0.,position,1.,0.,lambda pos:True))
        self.assertEqual(len(w.agents),before-1)
        self.assertEqual(len(w.frame(0.)),before-1)
        self.assertGreater(p.materials.stats["carcass_kg_added"],gained)
        self.assertEqual(a.counters["meat_kg_eaten"],0)
        self.assertAlmostEqual(p.materials.report()["material_balance_error_kg"],0.,places=6)

    def test_fresh_agent_cannot_capture_without_visible_animal(self):
        p=self.create()
        a=p.people[0]
        state=p._sense(a,45.,())
        self.assertEqual(a.bot.action_weights(state)[CATCH],0.)
        self.assertIsNone(p._hunt_choice(a,state))
        self.assertFalse(a.cognition.skills)

    def test_real_steps_and_json_reports(self):
        p=self.create()
        p.advance(1800.)
        with TemporaryDirectory() as d:
            p.save(d)
            pop=json.loads((Path(d)/"population_report.json").read_text())
            research=json.loads((Path(d)/"research_report.json").read_text())
        self.assertEqual(pop["version"],"1.14")
        self.assertEqual(pop["development"]["cognition"],research["cognition"])
        self.assertEqual(set(research["individual_cognition"]),{"Adam","Eva"})
        self.assertGreater(sum(len(a.cognition.skills) for a in p.people),0)
        self.assertEqual(len({id(a.cognition) for a in p.people}),2)


if __name__=="__main__":
    unittest.main()
