import unittest
from genesis.inquiry import InquiryMemory, Study, NO_EFFECT
from genesis.population import Population, COMMUNITY_RADIUS
from genesis.ecosystem import Ecosystem
from genesis.local_weather import SUMMER_START
from test_habitat import fixture


class InquiryTests(unittest.TestCase):
    def test_compare_repeated_observations(self):
        m=InquiryMemory()
        a=(0,0)
        b=(1,0)
        for t in (1,2):
            m.record(1,a,NO_EFFECT,(0,0),t)
        self.assertIn(1,m.questions)
        self.assertEqual(m.propose(b,[True]*4,(1,0),3),Study("test",1,1))
        m.record(1,b,"changed",(1,0),3,study=Study("test",1,1))
        self.assertEqual(m.stats["repeated_contrasts"],0)
        m.record(1,b,"changed",(1,0),6,study=Study("test",1,1))
        self.assertEqual(m.stats["repeated_contrasts"],1)
        self.assertEqual(m.stats["reproduced_results"],1)
        self.assertNotIn(1,m.questions)

    def test_effect_loss_and_independence(self):
        m,n=InquiryMemory(),InquiryMemory()
        m.record(3,(0,),"changed",(2,2),1,verify_novel=True)
        m.record(3,(0,),"changed",(2,2),2,study=Study("test",3,3))
        self.assertNotIn(3,m.questions)
        m.remember_effect(3,(0,),(1,),"changed",(2,2),2,(0,))
        m.observe_effects((0,),(3,2),5)
        self.assertEqual(m.stats["effects_lost"],0)
        m.observe_effects((0,),(2,2),6)
        self.assertEqual(m.questions[3].reason,"effect_lost")
        self.assertFalse(n.questions)
        self.assertFalse(n.evidence)

    def test_preparation_from_observed_transition(self):
        m=InquiryMemory()
        m.record(2,(1,0),"changed",(4,4),1)
        m.record(2,(0,0),NO_EFFECT,(2,2),2)
        m.remember_transition(1,(0,0),(1,0))
        self.assertEqual(m.propose((0,0),[False,True,False],(2,2),3),Study("prepare",1,2))

    def test_witness_is_not_self_experience(self):
        m=InquiryMemory()
        m.hear_example(1,"changed",(1,2),3)
        m.hear_example(1,"changed",(1,2),4)
        self.assertEqual(m.stats["peer_examples"],1)
        self.assertFalse(m.evidence)
        self.assertFalse(m.questions)

    def test_no_illegal_attempt_and_bounded_history(self):
        m=InquiryMemory()
        for i in range(70):
            m.record(0,(i,),NO_EFFECT,(0,0),i)
        self.assertEqual(len(m.evidence[0]),40)
        m.record(1,(0,),NO_EFFECT,(0,0),70)
        m.record(1,(0,),NO_EFFECT,(0,0),71)
        self.assertIsNone(m.propose((0,),[False,False],(0,0),72))

    def test_actual_population_report(self):
        pop=Population(Ecosystem(fixture(),20334247,calendar_offset_days=SUMMER_START,habitat_radius=COMMUNITY_RADIUS),community=True)
        pop.advance(1800.)
        research=pop.progress()["development"]["research"]
        self.assertEqual(len({id(p.inquiry) for p in pop.people}),22)
        self.assertGreater(research["questions_opened"],0)
        self.assertGreater(research["intentional_tests"],0)
        self.assertLessEqual(research["reproduced_results"],research["intentional_tests"])
        self.assertEqual(research["intentional_tests"],sum(p.inquiry.stats["intentional_tests"] for p in pop.people))
        self.assertEqual(research["open_questions"],sum(len(p.inquiry.questions) for p in pop.people if p.body.alive))

    def test_close_sightings_match_display_positions(self):
        pop=Population(Ecosystem(fixture(),123,calendar_offset_days=SUMMER_START))
        frames=pop.wildlife.frame(0.)
        self.assertTrue(frames)
        center=(frames[0].x,frames[0].y)
        near=pop.wildlife.close_sightings(0.,[center],radius=1.)[0]
        expected={f.identity for f in frames if (f.x-center[0])**2+(f.y-center[1])**2<=1.}
        self.assertEqual({v[0] for v in near},expected)


if __name__=="__main__":
    unittest.main()
