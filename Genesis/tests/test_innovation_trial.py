import json
import unittest
from dataclasses import replace
from unittest.mock import patch

from genesis.experiment import TAKE, DROP
from genesis.comfort_trial import MaterialObject
from genesis.innovation_trial import InnovationHabitat, InnovationLearner, NaturalVessel, NaturalPart, MaterialAssembly, WORK, JOIN, SEPARATE
from genesis.life_benchmark import BenchmarkPair, evaluate_pair, live_observation
from genesis.rest_trial import REST
from genesis.sequence_trial import public_context, WitnessedTransition
from genesis.water_trial import DIP, VESSEL


class InnovationTests(unittest.TestCase):
    def setUp(self):
        self.pair=BenchmarkPair(version=32)
        self.env=self.pair.env
        self.bot=self.pair.subjects[0].bot
        self.session=self.bot.session
        self.env.lion.health=self.env.cat.health=0.
        self.view=replace(self.env.planning_perception(0,self.env.observe(0)),
                          tick=30,awake=True,needs=(.5,.3,.2),energy=.8,
                          noticed_threat=None,fear=0.,micro_path=(),injury=0.,health=1.,
                          companion_position=None,peer_contact=False,heard_signal=False,
                          technical_effect=None,technical_witness=None)

    def perceived(self,i=0):
        return self.env.planning_perception(i,self.env.observe(i))

    def focus(self,obj):
        obj.cell=self.env.bodies[0].position
        self.env.focus[0]=obj.id

    def gourd(self):
        return next(o for o in self.env.objects.values() if isinstance(o,NaturalVessel) and o.material=="gourd")

    def test_version_resources_and_old_version(self):
        self.assertIs(type(self.env),InnovationHabitat)
        self.assertIs(type(self.bot),InnovationLearner)
        self.assertEqual(self.env.food_remaining(),BenchmarkPair(version=31).env.food_remaining())
        self.assertEqual(self.env.water_balance(),self.env.source_initial_ml)
        self.assertEqual(live_observation(self.pair,"test")["schema"],"genesis-live-observation-v32")
        self.assertEqual(len({o.capacity_ml for o in self.env.objects.values() if isinstance(o,NaturalVessel) and o.capacity_ml}),3)
        self.assertEqual(self.gourd().capacity_ml,0)
        self.assertNotIn("reproduced_observed_effects",live_observation(self.pair,"test")["individuals"][0])

    def test_closed_object_cannot_fill_until_actually_worked(self):
        e=self.env
        obj=self.gourd()
        e.bodies[0].position=sorted(e.water_sites())[0]
        self.focus(obj)
        e.step((TAKE,REST))
        self.assertEqual(e.hands[0],obj.id)
        self.assertIsNone(self.perceived().held_vessel)
        initial=e.source_ml
        e.step((DIP,REST))
        self.assertEqual(obj.water_ml,0)
        self.assertEqual(initial,e.source_ml)
        for _ in range(12):
            before=self.perceived()
            e.step((WORK,REST))
            self.session.transition(before,WORK,self.perceived())
            if obj.capacity_ml:
                break
        self.assertEqual(obj.capacity_ml,obj.potential_ml)
        self.assertIn(obj.id,self.session.worked_objects)
        self.assertFalse(self.session.validated_objects)
        before=self.perceived()
        e.step((DIP,REST))
        after=self.perceived()
        self.session.transition(before,DIP,after)
        self.assertGreater(obj.water_ml,500)
        self.assertIn(obj.id,self.session.validated_objects)
        self.assertEqual(self.session.learned_volumes[obj.id],obj.water_ml)
        self.assertEqual(e.water_balance(),e.source_initial_ml)
        self.assertAlmostEqual(e.natural_mass(),e.natural_initial_mass)

    def test_join_and_separate_preserve_mass_and_water(self):
        e=self.env
        vessel=next(o for o in e.objects.values() if isinstance(o,NaturalVessel) and o.capacity_ml)
        leaf=next(o for o in e.objects.values() if isinstance(o,NaturalPart) and o.kind==12)
        e.bodies[0].position=sorted(e.water_sites())[0]
        self.focus(vessel)
        e.step((TAKE,REST))
        e.step((DIP,REST))
        e.step((DROP,REST))
        self.focus(leaf)
        e.step((TAKE,REST))
        self.focus(vessel)
        e.step((JOIN,REST))
        self.assertNotIn(leaf.id,e.objects)
        self.assertEqual(vessel.components,[leaf])
        self.assertGreater(vessel.cover_fraction,0.)
        self.assertAlmostEqual(vessel.mass,vessel.dry_mass_kg+leaf.mass+vessel.water_ml/1000.)
        self.assertEqual(e.water_balance(),e.source_initial_ml)
        self.focus(vessel)
        e.step((SEPARATE,REST))
        self.assertIn(leaf.id,e.objects)
        self.assertFalse(vessel.components)
        self.assertAlmostEqual(e.natural_mass(),e.natural_initial_mass)
        self.assertEqual(e.water_balance(),e.source_initial_ml)

    def test_solid_assemblies_are_physical_and_reversible(self):
        e=self.env
        first,second=[o for o in e.objects.values() if isinstance(o,MaterialObject) and o.portable and o.mass<.85][:2]
        fibre=next(o for o in e.objects.values() if isinstance(o,NaturalPart) and o.kind==13)
        self.focus(fibre)
        e.step((TAKE,REST))
        self.focus(first)
        e.step((JOIN,REST))
        assembly=e.objects[first.id]
        self.assertIsInstance(assembly,MaterialAssembly)
        self.assertEqual(len(assembly.components),1)
        self.focus(second)
        e.step((TAKE,REST))
        self.focus(assembly)
        e.step((JOIN,REST))
        self.assertEqual(len(assembly.components),2)
        self.assertNotIn(second.id,e.objects)
        self.assertAlmostEqual(assembly.mass,first.mass+fibre.mass+second.mass)
        self.assertAlmostEqual(e.solid_material_mass(),e.material_initial_mass)
        self.assertAlmostEqual(e.natural_mass(),e.natural_initial_mass)
        self.focus(assembly)
        e.step((SEPARATE,REST))
        self.assertIn(second.id,e.objects)
        self.focus(assembly)
        e.step((SEPARATE,REST))
        self.assertIn(fibre.id,e.objects)
        self.assertAlmostEqual(assembly.mass,first.mass)
        self.assertAlmostEqual(e.solid_material_mass(),e.material_initial_mass)

    def test_progress_can_be_continued_from_real_experience(self):
        e=self.env
        obj=self.gourd()
        self.focus(obj)
        before=self.perceived()
        e.step((WORK,REST))
        after=self.perceived()
        self.session.transition(before,WORK,after)
        self.assertEqual(self.session.ongoing_work[0],obj.id)
        self.assertEqual(obj.capacity_ml,0)
        with patch.object(self.bot.rng,"random",return_value=0.):
            self.assertEqual(self.bot.innovation_choice(after,self.session,self.bot.rng),WORK)
        self.assertEqual(self.session.stats["technology_progress_continuations"],1)

    def test_technical_effect_visible_only_when_observable(self):
        e=self.env
        e.bodies[1].position=e.bodies[0].position
        obj=self.gourd();self.focus(obj)
        e.step((WORK,REST))
        self.assertIsNotNone(self.perceived().technical_effect)
        witness=self.perceived(1).technical_witness
        self.assertIsNotNone(witness)
        self.assertEqual(witness[1],WORK)
        other=self.pair.subjects[1].bot.session
        other.perceive(self.perceived(1))
        self.assertEqual(other.stats["learning_observed_actions"],1)
        self.assertFalse(other.own_outcomes)
        e.bodies[1].position=(10,10)
        e.step((WORK,REST))
        self.assertIsNone(self.perceived(1).technical_witness)

    def test_first_imitation_is_not_independent_application(self):
        v,s=self.view,self.session
        sample=WitnessedTransition(v.tick,public_context(v),4,public_context(v),0)
        s.perceive(replace(v,witnessed_transition=sample))
        s.transition(v,4,replace(v,tick=31,needs=(.12,.3,.2)))
        self.assertEqual(s.stats["learning_possible_first_imitation"],1)
        self.assertEqual(s.stats["learning_later_independent_application"],0)
        self.assertEqual(s.stats["social_observed_then_reproduced"],0)
        witnessed=replace(v,tick=50,peer_contact=True)
        s.transition(witnessed,4,replace(witnessed,tick=51,needs=(.12,.3,.2)))
        self.assertEqual(s.stats["learning_later_independent_application"],0)
        independent=replace(v,tick=65,position=(5,4))
        s.transition(independent,4,replace(independent,tick=66,needs=(.12,.3,.2)))
        self.assertEqual(s.stats["learning_later_independent_application"],1)
        self.assertEqual(s.stats["learning_context_transfer"],1)

    def test_preexisting_skill_not_classified_as_imitation(self):
        v,s=self.view,self.session
        s.transition(v,4,replace(v,tick=31,needs=(.12,.3,.2)))
        sample=WitnessedTransition(32,public_context(v),4,public_context(v),0)
        s.perceive(replace(v,tick=32,witnessed_transition=sample))
        s.transition(replace(v,tick=33),4,replace(v,tick=34,needs=(.12,.3,.2)))
        self.assertEqual(s.stats["learning_possible_first_imitation"],0)
        self.assertEqual(s.stats["learning_previously_known_reapplied"],1)

    def test_emotions_follow_real_outcomes_are_individual(self):
        v,s=self.view,self.session
        for n in range(4):
            s.transition(replace(v,tick=30+n),4,replace(v,tick=31+n))
        frustration=s.emotions["frustration"]
        self.assertGreater(frustration,0.)
        self.assertEqual(s.emotions["joy"],0.)
        s.transition(replace(v,tick=34),4,replace(v,tick=35,needs=(.1,.3,.2)))
        self.assertGreater(s.emotions["joy"],0.)
        self.assertLess(s.emotions["frustration"],frustration)
        self.assertEqual(self.pair.subjects[1].bot.session.emotions["joy"],0.)
        s.perceive(replace(v,tick=40,companion_position=(2,2),peer_contact=True))
        s.perceive(replace(v,tick=41,peer_dead_visible=False))
        self.assertEqual(s.emotions["sadness"],0.)
        s.perceive(replace(v,tick=42,peer_dead_visible=True))
        self.assertGreater(s.emotions["sadness"],0.)
        s.perceive(replace(v,tick=43,peer_dead_visible=True))
        self.assertEqual(s.stats["emotion_observed_companion_loss"],1)

    def test_learned_volume_changes_transport_comparison(self):
        b,s=self.bot,self.session
        source,cache=(4,3),(2,3)
        v=replace(self.view,position=source,needs=(.15,.35,.1),energy=.9,tick=100,
                  held_vessel=None,held_id=None,held_water=0,held_cue="",source_reachable=True,
                  source_sites=(source,),vessels=((901,source,0,False),(902,source,0,False)),
                  protection=((cache,.8,.8,0.,.9),),dangers=())
        routes={source:{source:(0.,()),cache:(2.,(3,3))},cache:{cache:(0.,()),source:(2.,(1,1))}}
        b.rate_samples=[10]*3
        b.rates=[.001,.0022,.004]
        b.water_relief_samples=4
        b.water_relief_per_ml=.0008
        b.experiences[(DROP,0,0,0,VESSEL,"released")]=1
        state=list(self.env.observe(0));state[23]=0
        with patch.object(b,"knows",return_value=True),patch.object(b,"safe_route",return_value=True),patch.object(s,"paths",side_effect=lambda vv:routes[vv.position]),patch.object(b,"suitable_caches",return_value=[(.8,cache,.8)]),patch.object(b,"planning_horizon",return_value=120),patch.object(b,"water_target",return_value=800.):
            s.learned_volumes={901:200,902:1100}
            plan=b.new_water_trip(state,v,s)
            self.assertEqual(plan["vessel"],902)
            self.assertEqual(plan["estimated_transport_ml"],1100)
            s.learned_volumes={901:1100,902:200}
            plan=b.new_water_trip(state,v,s)
            self.assertEqual(plan["vessel"],901)

    def test_frozen_evaluation_does_not_change_models(self):
        for _ in range(30):
            self.pair.tick()
        bots=[s.bot for s in self.pair.subjects]
        before=[json.dumps(b.snapshot(),sort_keys=True,allow_nan=False) for b in bots]
        self.assertEqual(len(evaluate_pair(bots,episodes=1)),2)
        self.assertEqual(before,[json.dumps(b.snapshot(),sort_keys=True,allow_nan=False) for b in bots])


if __name__=="__main__":
    unittest.main()
