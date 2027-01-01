import json
import unittest
from dataclasses import replace
from random import Random

from genesis.defense_trial import DefenseHabitat, DefenseLearner, FREEZE, HIDE, VIGILANCE, DEFEND, wall_blocks, enclosure
from genesis.foresight_trial import ForesightHabitat, REGROWTH_TICKS
from genesis.life_benchmark import BenchmarkPair, evaluate_pair
from genesis.fauna import MEAT
from genesis.water_trial import SOURCE_ML


class DefenseTests(unittest.TestCase):
    def setUp(self):
        self.env = DefenseHabitat(123)
        self.env.cat.health = self.env.lion.health = 0.
        self.env.bodies[0].position = (4,4)
        self.env.bodies[1].position = (8,8)
        self.bot = DefenseLearner("Adam",123)

    def view(self,i=0):
        s = self.env.observe(i)
        return s,self.env.planning_perception(i,s)

    def hunting(self):
        env = self.env
        env.lion.health = 1.
        env.lion.position = (4,3)
        env.lion.hunger = .8
        env.lion.thirst = .1
        env.lion.fatigue = .1
        env.lion.cooldown = 0
        env.bodies[0].heading = 0
        for obj in env.objects.values():
            if obj.kind == MEAT:
                obj.cell = (8,8)

    def test_world_and_no_preinstalled_known_safety(self):
        other = ForesightHabitat(123)
        self.assertEqual(self.env.food,other.food)
        self.assertEqual([o.snapshot() for o in self.env.objects.values()],
                         [o.snapshot() for o in other.objects.values()])
        self.assertFalse(self.env.defense[0].edges)
        self.assertFalse(self.env.defense[0].attacks)
        self.assertFalse(self.env.defense[0].quiet)
        self.env.bodies[0].position = (8,8)
        self.env.bodies[0].heading = 0
        _,v = self.view()
        self.assertFalse(v.cover_edges)
        self.assertFalse(v.cover_scores)
        self.assertFalse(v.cover_experience)

    def test_geometry_observed_only_by_local_person(self):
        self.env.bodies[0].position = (2,1)
        self.env.bodies[0].heading = 3
        _,v = self.view()
        self.assertTrue(v.cover_edges)
        self.assertTrue(all(0 <= n < 9 for edge in v.cover_edges for cell in edge for n in cell))
        self.assertFalse(self.env.defense[1].edges)
        self.assertFalse(v.cover_experience)

    def test_directional_cover_is_not_coordinate_specific(self):
        edges = (((4,4),(5,4)),((5,4),(4,4)))
        self.assertTrue(wall_blocks((5,4),(4,4),edges))
        self.assertFalse(wall_blocks((4,3),(4,4),edges))
        self.assertGreater(enclosure((4,4),edges),0.)
        _,v = self.view()
        origin = (5,5)
        v = replace(v,position=origin,threat_cell=(6,4),fear=.8,cover_edges=edges,
                    cover_scores=(((4,4),.25),),cover_experience=(),regional_risk=(),
                    cells=frozenset((origin,(4,5),(4,4))),walls=0,dangers=(),needs=(.2,.2,.3))
        session = self.bot.session
        session.perceive(v)
        goal,route = self.bot.cover_choice(v,session)
        self.assertEqual(goal.cell,(4,4))
        self.assertEqual(goal.action,HIDE)
        self.assertEqual(route,(3,0))

    def test_risk_generalizes_only_after_experience(self):
        self.assertEqual(self.env.risk_at(0,(4,5)),0.)
        self.env.learn_threat(0,"lion",(4,4),True)
        self.assertGreater(self.env.risk_at(0,(4,4)),self.env.risk_at(0,(4,5)))
        self.assertGreater(self.env.risk_at(0,(4,5)),0.)
        self.assertEqual(self.env.risk_at(0,(8,8)),0.)
        self.assertEqual(self.env.risk_at(1,(4,4)),0.)

    def test_measurable_rapid_reaction_before_contact(self):
        self.hunting()
        env = self.env
        env.step((VIGILANCE,6))
        self.assertEqual(env.ticks,1)
        self.assertEqual(env.bodies[0].ticks,1)
        self.assertEqual(env.reaction_moves[0][0],(4,4))
        self.assertEqual(env.distance(*env.reaction_moves[0]),1.)
        self.assertEqual(env.fauna_contacts[0]["lion_attacks"],0)
        self.assertEqual(env.defense[0].counters["rapid_retreat_steps"],1)
        self.assertTrue(env.food_regrowth_stats()["conserved"])
        self.assertEqual(env.water_balance(),SOURCE_ML)

    def test_already_moved_cannot_get_an_extra_cell(self):
        env = self.env
        env.step_origins[0] = (4,3)
        env.reaction(0,(4,3),False,1.)
        self.assertIsNone(env.reaction_moves[0])
        self.assertEqual(env.bodies[0].position,(4,4))

    def test_exhausted_sleeper_can_still_be_attacked(self):
        self.hunting()
        env = self.env
        env.bodies[0].fatigue = .96
        env.step((6,6))
        self.assertIsNone(env.reaction_moves[0])
        self.assertEqual(env.foresight_counters[0]["sound_wakings"],1)
        self.assertEqual(env.defense[0].counters["wake_too_late_to_react"],1)
        self.assertEqual(env.fauna_contacts[0]["lion_attacks"],1)

    def test_reflex_not_triggered_without_animal_movement(self):
        self.hunting()
        self.env.move_animal(self.env.lion,self.env.lion.position)
        self.assertIsNone(self.env.reaction_moves[0])

    def test_freezing_is_not_invisibility(self):
        env = self.env
        env.lion.health = 1.
        env.lion.position = (4,1)
        env.postures[0] = "freeze"
        self.assertIsNone(env.human_or_cat_prey())
        env.lion.position = (4,2)
        self.assertEqual(env.human_or_cat_prey()[1],0)
        env.lion.position = (4,1)
        self.assertEqual(env.human_or_cat_prey()[1],0)

    def test_defense_reduces_but_does_not_cancel_contact_damage(self):
        env = self.env
        env.lion.health = 1.
        env.lion.position = env.bodies[0].position
        env.postures[0] = "defend"
        env.lion_attack(env.bodies[0],0,[0.,0.])
        self.assertAlmostEqual(env.bodies[0].health,1-.22*.8)
        self.assertEqual(env.fauna_contacts[0]["lion_attacks"],1)
        self.assertEqual(env.defense[0].counters["braced_contacts"],1)

    def test_regrowth_and_frozen_models(self):
        p = BenchmarkPair(version=16)
        self.assertIs(type(p.env),DefenseHabitat)
        for _ in range(250):
            if not p.tick():
                break
            self.assertTrue(p.env.food_regrowth_stats()["conserved"])
            self.assertEqual(p.env.water_balance(),SOURCE_ML)
        report = p.env.contact_summary()
        self.assertEqual(report,json.loads(json.dumps(report,allow_nan=False)))
        bots = [s.bot for s in p.subjects]
        before = [bot.snapshot() for bot in bots]
        evaluation = evaluate_pair(bots,episodes=1)
        self.assertEqual([bot.snapshot() for bot in bots],before)
        self.assertEqual(len(evaluation),2)
        for answer in evaluation:
            data = answer["experiment_totals"]
            self.assertEqual(data.get("sleep_completed",0),data.get("foresight_sleep_completed",0))


if __name__ == "__main__":
    unittest.main()
