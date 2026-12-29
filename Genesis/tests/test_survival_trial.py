import json
import unittest
from dataclasses import replace
from unittest.mock import patch

from genesis.survival_trial import (SurvivalHabitat, SurvivalLearner, SurvivalSession,
    crosses_boulder, SUBSTEPS, CELL_METRES, CAUTION_DECAY)
from genesis.defense_trial import DefenseHabitat, VIGILANCE, HIDE, wall_blocks
from genesis.fauna import MEAT, SHELTER, WATER_CELL
from genesis.life_benchmark import BenchmarkPair, evaluate_pair
from genesis.planning import neighbor
from genesis.water_trial import SOURCE_ML


class SurvivalTests(unittest.TestCase):
    def setUp(self):
        self.env=SurvivalHabitat(10000)
        self.env.cat.health=self.env.lion.health=0.
        self.env.bodies[0].position=(3,7)
        self.env.bodies[1].position=(8,8)

    def view(self,i=0):
        s=self.env.observe(i)
        return s,self.env.planning_perception(i,s)

    def test_boulder_does_not_replace_resources(self):
        for seed in range(15):
            e=SurvivalHabitat(seed)
            old=DefenseHabitat(seed)
            self.assertEqual(e.food,old.food)
            self.assertEqual(e.food_remaining(),50)
            self.assertEqual(e.water_balance(),SOURCE_ML)
            self.assertEqual([o.snapshot() for o in e.objects.values() if o is not e.boulder],
                             [o.snapshot() for o in old.objects.values()])
            self.assertFalse(e.boulder.portable)
            self.assertNotIn(e.boulder.cell,SHELTER|e.water)
            self.assertTrue(all(b.position!=e.boulder.cell for b in e.bodies))
            self.assertFalse(e.defense[0].edges)

    def test_boulder_blocks_sight_and_travel_not_all_directions(self):
        e=self.env
        x,y=e.boulder.cell
        left,right=(x-1,y),(x+1,y)
        self.assertTrue(crosses_boulder(left,right,(x,y)))
        self.assertFalse(crosses_boulder((x-1,y-1),(x+1,y-1),(x,y)))
        self.assertFalse(e.line_clear(left,right))
        self.assertEqual(e.neighbor(left,1),left)
        e.lion.health=1.
        e.lion.position=left
        self.assertNotIn(e.boulder.cell,[c for _,c in e.animal_neighbors(e.lion,left)])
        e.bodies[0].position=right
        e.bodies[0].heading=3
        self.assertIsNone(e.human_or_cat_prey())
        s,v=self.view()
        self.assertEqual(v.known_boulder,e.boulder.cell)
        self.assertTrue(wall_blocks(left,right,v.cover_edges))
        session=SurvivalSession()
        session.perceive(v)
        self.assertNotIn(e.boulder.cell,session.paths(v))
        self.assertFalse(e.defense[1].edges)
        for _ in range(7):
            from genesis.causal_trial import CausalHabitat
            CausalHabitat.move_animal(e,e.lion,right)
        self.assertEqual(e.lion.position,right)

    def test_boulder_can_be_chosen_as_directional_cover(self):
        e=self.env
        x,y=e.boulder.cell
        origin=(x+1,y-2)
        middle=(x+1,y-1)
        sheltered=(x+1,y)
        threat=(x-2,y)
        e.bodies[0].position=origin
        e.bodies[0].heading=2
        s,v=self.view()
        self.assertEqual(v.known_boulder,e.boulder.cell)
        v=replace(v,position=origin,threat_cell=threat,fear=.9,caution=.9,
                  needs=(.2,.2,.2),regional_risk=(),dangers=(),
                  cells=frozenset((origin,middle,sheltered)),walls=0,
                  cover_scores=((sheltered,.25),))
        bot=SurvivalLearner("Adam",123)
        bot.session.perceive(v)
        goal,route=bot.cover_choice(v,bot.session)
        self.assertEqual(goal.cell,sheltered)
        self.assertEqual(goal.action,HIDE)
        self.assertEqual(route,(2,2))
        self.assertFalse(e.line_clear(threat,sheltered))

    def test_unseen_boulder_not_given_to_planner(self):
        e=self.env
        e.bodies[0].position=(0,0)
        e.bodies[0].heading=0
        _,v=self.view()
        self.assertIsNone(v.known_boulder)
        self.assertFalse(any(e.boulder.cell in edge for edge in v.cover_edges))

    def test_persistent_caution_does_not_require_current_threat(self):
        e=self.env
        e.learn_threat(0,"lion",(3,7),True)
        for _ in range(8):
            e.step((6,6))
        _,v=self.view()
        self.assertIsNone(v.threat_cell)
        self.assertGreater(v.caution,.25)
        self.assertGreater(dict(v.regional_risk)[(3,7)],0.)
        self.assertEqual(e.survival[1].alert,0.)
        self.assertLess(v.caution,1.)

    def test_caution_scan_checks_route_not_fixed_shelter(self):
        s,v=self.view()
        v=replace(v,caution=.8,fear=0.,regional_risk=((neighbor(v.position,1),1.),),needs=(.2,.2,.2),heading=1)
        bot=SurvivalLearner("Adam",10)
        with patch.object(DefenseHabitat,"required_action",return_value=None):
            from genesis.defense_trial import DefenseLearner
            with patch.object(DefenseLearner,"planning_action",return_value=1):
                self.assertEqual(bot.planning_action(s,v),VIGILANCE)
                after=replace(v,tick=v.tick+1)
                bot.session.transition(v,VIGILANCE,after)
                self.assertIn((v.position,1),bot.session.checked)
                self.assertEqual(bot.planning_action(s,after),1)

    def test_no_scan_when_urgent_or_unlearned(self):
        s,v=self.view()
        v=replace(v,caution=.9,fear=0.,regional_risk=((neighbor(v.position,1),1.),),needs=(.85,.2,.2))
        bot=SurvivalLearner("Adam",10)
        from genesis.defense_trial import DefenseLearner
        with patch.object(DefenseLearner,"planning_action",return_value=1):
            self.assertEqual(bot.planning_action(s,v),1)
            self.assertEqual(bot.planning_action(s,replace(v,caution=0.,needs=(.2,.2,.2))),1)

    def test_injury_impairs_motion_and_can_heal(self):
        e=self.env
        b=e.bodies[0]
        e.lion.health=1.
        e.lion.position=b.position
        e.lion_attack(b,0,[0.,0.])
        self.assertGreater(e.survival[0].injury,0.)
        self.assertLess(e.mobility(0),1.)
        self.assertFalse(e.can_move(0))
        self.assertTrue(any(e.can_move(0) for _ in range(8)))
        injury=e.survival[0].injury
        e.lion.health=0.
        b.hunger=b.thirst=.1
        e.step((6,6))
        self.assertLess(e.survival[0].injury,injury)
        self.assertEqual(e.survival[1].injury,0.)

    def test_sprint_path_no_collision_fatigue_cost(self):
        e=self.env
        b=e.bodies[0]
        b.position=(5,7)
        e.lion.position=(2,7)
        e.lion.health=1.
        e.learn_threat(0,"lion",e.lion.position,True)
        e.lion.behavior="hunting"
        b.heading=3
        initial=b.fatigue
        e.move_animal(e.lion,b.position)
        path=e.micro_paths[0]
        self.assertGreater(len(path),1)
        self.assertLessEqual(len(path)-1,SUBSTEPS)
        self.assertTrue(all(e.distance(a,z)==1. and z!=e.boulder.cell for a,z in zip(path,path[1:])))
        self.assertGreater(b.fatigue,initial)
        self.assertLessEqual(e.encounter_substeps,SUBSTEPS)
        self.assertEqual(e.ticks,0)
        self.assertEqual(b.ticks,0)
        before=e.encounter_count
        e.move_animal(e.lion,b.position)
        self.assertEqual(e.encounter_count,before)
        self.assertEqual(e.survival_stats(0)["sprint_distance_m"],(len(path)-1)*CELL_METRES)

    def test_sleeping_exhausted_still_vulnerable(self):
        e=self.env
        b=e.bodies[0]
        b.position=(5,7)
        b.heading=3
        b.fatigue=.99
        b.sleeping=True
        e.lion.health=1.
        e.lion.position=(4,7)
        e.lion.behavior="hunting"
        e.move_animal(e.lion,b.position)
        e.lion_attack(b,0,[0.,0.])
        self.assertEqual(e.fauna_contacts[0]["lion_attacks"],1)
        self.assertFalse(e.micro_paths[0])

    def test_sprint_session_only_records_adjacent_edges(self):
        _,v=self.view()
        p=(3,7)
        mid=(4,7)
        end=(5,7)
        v=replace(v,position=p)
        after=replace(v,position=end,micro_path=(p,mid,end),reaction_move=(p,end))
        session=SurvivalSession()
        session.transition(v,6,after)
        self.assertIn((p,mid),session.traversed)
        self.assertIn((mid,end),session.traversed)
        self.assertNotIn((p,end),session.traversed)

    def test_version_resources_and_frozen_evaluation(self):
        p=BenchmarkPair(version=17)
        self.assertIs(type(p.env),SurvivalHabitat)
        for _ in range(240):
            if not p.tick():
                break
            self.assertTrue(p.env.food_regrowth_stats()["conserved"])
            self.assertEqual(p.env.water_balance(),SOURCE_ML)
        report=p.env.contact_summary()
        self.assertEqual(report,json.loads(json.dumps(report,allow_nan=False)))
        bots=[s.bot for s in p.subjects]
        before=[b.snapshot() for b in bots]
        evaluation=evaluate_pair(bots,episodes=1)
        self.assertEqual([b.snapshot() for b in bots],before)
        self.assertEqual(len(evaluation),2)


if __name__=="__main__":
    unittest.main()
