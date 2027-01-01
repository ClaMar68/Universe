import json
import unittest
from dataclasses import replace
from unittest.mock import Mock

from genesis.experiment import TAKE, STRIKE, INSPECT
from genesis.food_chain_trial import (FoodChainHabitat,FoodChainLearner,FoodChainSession,Sheep,Carcass,
    TissuePiece,AnimalProxy,DAY_TICKS,GESTATION_TICKS,MATURITY_TICKS,SPOIL_TICKS,FRESH_TICKS)
from genesis.innovation_trial import InnovationHabitat
from genesis.life_benchmark import BenchmarkPair,live_observation,evaluate_pair
from genesis.rest_trial import REST


class FoodChainTests(unittest.TestCase):
    def setUp(self):
        self.pair = BenchmarkPair(version=33)
        self.env = self.pair.env
        self.bot = self.pair.subjects[0].bot

    def isolate(self):
        self.env.lion.health = self.env.cat.health = 0.

    def carcass(self,sheep=None):
        e = self.env
        sheep = e.sheep[0] if sheep is None else sheep
        sheep.health = 0.
        e.sheep_died(sheep,"test")
        return next(o for o in e.objects.values() if isinstance(o,Carcass) and o.animal_id==sheep.identity)

    def test_v33_initial_herd_and_legacy(self):
        e = self.env
        self.assertIs(type(e),FoodChainHabitat)
        self.assertIs(type(self.bot),FoodChainLearner)
        self.assertEqual(len(e.sheep),8)
        self.assertEqual(sum(s.sex=="female" for s in e.sheep),4)
        self.assertEqual(sum(s.sex=="male" for s in e.sheep),4)
        self.assertEqual(len({s.position for s in e.sheep}),8)
        self.assertTrue(all(s.alive and s.mature and s.position in e.grass for s in e.sheep))
        self.assertEqual(len([o for o in e.objects.values() if isinstance(o,AnimalProxy)]),8)
        old = BenchmarkPair(version=32)
        self.assertIs(type(old.env),InnovationHabitat)
        self.assertEqual(len(old.env.animals),2)
        self.assertEqual(e.initial_food,old.env.initial_food)
        self.assertEqual(live_observation(self.pair,"x")["schema"],"genesis-live-observation-v33")
        self.assertTrue(e.food_regrowth_stats()["conserved"])
        self.assertTrue(e.contact_summary()["food_chain_v33"]["population_conserved"])

    def test_five_day_gestation_separate_pairs_and_lambs(self):
        e = self.env
        cell = sorted(e.grass)[0]
        for s in e.sheep:
            s.position = cell
            e.sync_sheep(s)
        e.ticks = 12
        e.breed_sheep()
        mothers = [s for s in e.sheep if s.due_tick is not None]
        self.assertEqual(len(mothers),4)
        self.assertEqual(len({s.sire_id for s in mothers}),4)
        self.assertTrue(all(s.due_tick==12+GESTATION_TICKS for s in mothers))
        e.ticks = 12+GESTATION_TICKS-1
        e.breed_sheep()
        self.assertEqual(len(e.sheep),8)
        e.ticks += 1
        e.breed_sheep()
        self.assertEqual(len(e.sheep),12)
        lambs = e.sheep[8:]
        self.assertTrue(all(s.age_ticks==0 and not s.mature and s.mass_kg<10 and s.mother_id and s.father_id for s in lambs))
        self.assertEqual(e.herd_counts["births"],4)
        self.assertTrue(e.contact_summary()["food_chain_v33"]["population_conserved"])
        e.breed_sheep()
        self.assertEqual(len(e.sheep),12)

    def test_dead_ewes_do_not_give_birth_and_no_respawn(self):
        e = self.env
        ewe = next(s for s in e.sheep if s.sex=="female")
        ewe.due_tick=GESTATION_TICKS
        ewe.sire_id=e.sheep[1].uid
        c = self.carcass(ewe)
        self.assertIsNone(ewe.due_tick)
        e.ticks=GESTATION_TICKS
        e.breed_sheep()
        e.sheep_died(ewe,"test")
        self.assertEqual(len(e.sheep),8)
        self.assertEqual(e.herd_counts["deaths"],1)
        self.assertEqual(sum(isinstance(o,Carcass) for o in e.objects.values()),1)
        self.assertGreater(c.portions,0)
        self.assertTrue(e.food_regrowth_stats()["conserved"])

    def test_nursing_lamb_needs_mother_before_grazing(self):
        e=self.env
        self.isolate()
        mother=e.sheep[0]
        cell=next(iter(e.grass))
        mother.position=cell
        lamb=e.add_sheep(cell,"female",mother_id=mother.uid,father_id=e.sheep[1].uid)
        lamb.hunger=.7
        old=e.grass[cell]
        e.tick_sheep(lamb)
        self.assertEqual(lamb.behavior,"nursing")
        self.assertLess(lamb.hunger,.7)
        self.assertEqual(e.grass[cell],old)
        self.carcass(mother)
        lamb.hunger=.7
        e.tick_sheep(lamb)
        self.assertEqual(lamb.behavior,"seeking_mother")
        self.assertGreater(lamb.hunger,.7)
        self.assertEqual(e.grass[cell],old)

    def test_grazing_water_and_population_balance(self):
        e=self.env
        self.isolate()
        s=e.sheep[0]
        s.position=next(iter(e.grass))
        s.hunger=.7
        old=e.grass[s.position]
        e.tick_sheep(s)
        self.assertEqual(e.grass[s.position],old-250)
        self.assertLess(s.hunger,.7)
        e.ticks=DAY_TICKS
        e.regrow_grass()
        self.assertEqual(e.grass[s.position],old-250+e.grass_daily_growth_g)
        s.position=sorted(e.water_sites())[0]
        s.thirst=.8
        s.memory_water=True
        water=e.source_ml
        e.tick_sheep(s)
        self.assertLess(e.source_ml,water)
        self.assertEqual(e.water_balance(),e.source_initial_ml)
        self.assertTrue(e.contact_summary()["food_chain_v33"]["grass"]["conserved"])

    def test_lion_kills_without_satiation_and_eats_real_portions(self):
        e=self.env
        s=e.sheep[0]
        s.position=e.lion.position=sorted(e.grass)[0]
        e.sync_sheep(s)
        s.health=.01
        e.lion.hunger=.8
        e.lion.cooldown=0
        e.lion_attack(s,None,[0.,0.])
        self.assertFalse(s.alive)
        self.assertEqual(e.lion.hunger,.8)
        c=next(o for o in e.objects.values() if isinstance(o,Carcass))
        self.assertIs(e.find_meat(e.lion),c)
        portions=c.portions
        e.feed_animal(e.lion,c)
        self.assertLess(e.lion.hunger,.8)
        self.assertEqual(c.portions,portions-1)
        self.assertIsNotNone(e.lion_meal)
        while e.lion_meal is not None:
            e.feed_animal(e.lion,c)
        self.assertLessEqual(e.lion.hunger,.16)
        self.assertGreater(c.portions,0)
        self.assertEqual(e.tissue_counts["lion_eaten"],portions-c.portions)
        self.assertTrue(e.tissue_stats()["conserved"])
        self.assertTrue(e.food_regrowth_stats()["conserved"])

    def test_lion_detects_sheep_locally(self):
        e=self.env
        s=e.sheep[0]
        e.lion.position=s.position=sorted(e.grass)[0]
        for b in e.bodies:
            b.position=e.door_in
        e.cat.position=e.door_in
        prey=e.human_or_cat_prey()
        self.assertIs(prey[0],s)
        self.assertIsNone(prey[1])
        self.assertEqual(e.lion_sheep_target,s.uid)

    def test_actual_contact_alters_sheep_health_without_food_award(self):
        e=self.env
        self.isolate()
        s=e.sheep[0]
        b=e.bodies[0]
        b.position=s.position
        e.focus[0]=s.proxy_id
        before= s.health
        e.apply_object_action(0,STRIKE)
        self.assertLess(s.health,before)
        self.assertTrue(s.alive)
        self.assertFalse(e.tissue_by_origin)
        self.assertGreater(s.threat_until,e.ticks)

    def test_carcass_portion_can_be_picked_up_and_eaten_or_deposited(self):
        e=self.env
        self.isolate()
        c=self.carcass()
        b=e.bodies[0]
        b.position=c.cell
        b.hunger=.8
        e.focus[0]=c.id
        n=c.portions
        before=e.food_remaining()
        e.step((TAKE,REST))
        piece=e.held(0)
        self.assertIsInstance(piece,TissuePiece)
        self.assertEqual(c.portions,n-1)
        self.assertEqual(e.food_remaining(),before)
        e.step((4,REST))
        self.assertEqual(e.tissue_counts["human_eaten"],1)
        self.assertEqual(e.contacts[0]["food_eaten"],1)
        self.assertLess(b.hunger,.8)
        self.assertTrue(e.tissue_stats()["conserved"])
        self.assertTrue(e.food_regrowth_stats()["conserved"])
        self.assertTrue(e.water_balance()==e.source_initial_ml)

    def test_decay_preserves_portion_balance_from_carcass_and_piece(self):
        e=self.env
        self.isolate()
        c=self.carcass()
        e.bodies[0].position=c.cell
        e.focus[0]=c.id
        e.apply_object_action(0,TAKE)
        piece=e.held(0)
        e.ticks=FRESH_TICKS
        e.age_tissue()
        self.assertTrue(c.aged and piece.aged)
        e.ticks=SPOIL_TICKS
        count=c.initial_portions
        e.age_tissue()
        self.assertFalse(c.portions or piece.portions)
        self.assertIsNone(e.held(0))
        self.assertEqual(e.tissue_counts["spoiled"],count)
        self.assertTrue(e.tissue_stats()["conserved"])
        self.assertTrue(e.food_regrowth_stats()["conserved"])

    def test_feeding_witness_is_limited_and_not_personal_knowledge(self):
        e=self.env
        c=self.carcass()
        e.lion.position=c.cell
        e.bodies[0].position=c.cell
        e.bodies[1].position=e.door_in
        e.bodies[1].sleeping=True
        e.feed_animal(e.lion,c)
        self.assertIsNotNone(e.feeding_witness[0])
        self.assertIsNone(e.feeding_witness[1])
        view=e.planning_perception(0,e.observe(0))
        self.bot.session.perceive(view)
        self.assertEqual(self.bot.session.stats["food_chain_observed_animal_feeding"],1)
        self.assertFalse(self.bot.session.own_tissue)
        self.bot.session.perceive(view)
        self.assertEqual(self.bot.session.stats["food_chain_observed_animal_feeding"],1)

    def test_observed_feeding_invites_inspection_not_food_knowledge(self):
        e=self.env
        c=self.carcass()
        e.lion.position=e.bodies[0].position=c.cell
        e.focus[0]=c.id
        e.feed_animal(e.lion,c)
        view=replace(e.planning_perception(0,e.observe(0)),awake=True,needs=(.4,.2,.1),
                     energy=.85,noticed_threat=None,fear=0.,heard_signal=False)
        session=self.bot.session
        session.perceive(view)
        self.assertEqual(self.bot.skill_success[(view.selected_cue,4)],0)
        rng=Mock()
        rng.random.return_value=0.
        action=self.bot.observation_investigation(view,session,rng)
        self.assertEqual(action,INSPECT)
        self.assertFalse(session.own_tissue)
        self.assertEqual(session.stats["food_chain_investigation_attempts"],1)

    def test_non_sheep_prey_not_human_food(self):
        e=self.env
        e.cat.health=.01
        e.cat.position=e.lion.position=sorted(e.grass)[0]
        e.lion.hunger=.8
        e.lion.cooldown=0
        e.lion_attack(e.cat,None,[0.,0.])
        c=next(o for o in e.objects.values() if isinstance(o,Carcass))
        self.assertFalse(c.human_accessible)
        e.bodies[0].position=c.cell
        self.assertNotIn(c,e.local_targets(0))
        self.assertEqual(e.lion.hunger,.8)
        e.feed_animal(e.lion,c)
        self.assertLess(e.lion.hunger,.8)
        self.assertTrue(e.food_regrowth_stats()["conserved"])

    def test_frozen_evaluation_uses_v33_without_changing_training_model(self):
        p=self.pair
        for _ in range(25):
            p.tick()
        bots=[s.bot for s in p.subjects]
        before=[b.snapshot() for b in bots]
        result=evaluate_pair(bots,episodes=1)
        self.assertEqual(len(result),2)
        self.assertEqual(before,[b.snapshot() for b in bots])
        o=live_observation(p,"x")
        self.assertEqual(o,json.loads(json.dumps(o,allow_nan=False)))


if __name__=="__main__":
    unittest.main()
