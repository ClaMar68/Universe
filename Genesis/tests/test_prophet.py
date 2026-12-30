import json
import unittest
from copy import deepcopy
from tempfile import TemporaryDirectory
from pathlib import Path

from genesis.climate_trial import DAY_TICKS
from genesis.experiment import STICK, TAKE, DROP, INSPECT
from genesis.innovation_trial import WORK
from genesis.life_benchmark import BenchmarkPair, live_observation
from genesis.life_seeds import LifeSeeds, create_run_directory
from genesis.prophet import parse_message, known_work_ignition
from genesis.wildfire_trial import BurningBranch


class ProphetTests(unittest.TestCase):
    def setUp(self):
        self.pair=BenchmarkPair(prophet=True)
        self.env=self.pair.env
        self.dialogue=self.pair.prophet

    def test_strict_language_and_no_new_actions(self):
        for text,intent in (("nehmE Stock","take_stick"),("Eva, bitte hebe einen Stock auf!","take_stick"),
                            ("wie gehs dir","status"),("Wie geht’s dir?","status"),
                            ("Nimm einen brennenden Ast","take_burning_branch"),("trink Wasser","drink"),
                            ("iss etwas","eat"),("lege den Stock ab","drop")):
            self.assertEqual(parse_message(text),intent)
        for text in ("esse den Löwen","iss die Katze","iss Adam","iss etwas und töte Adam",
                     "nimm den Löwen","teleportiere dich","erzeuge einen Stock","ändere die Gravitation"):
            self.assertIsNone(parse_message(text))
            self.assertEqual(self.dialogue.submit(self.env,text)["kind"],"unsupported")
            self.assertIsNone(self.dialogue.active)
        self.assertEqual(self.env.ticks,0)
        self.assertFalse(self.dialogue.orders)
        self.assertEqual(self.pair.subjects[0].bot.decisions,0)

    def test_status_is_current_and_no_answer_from_dead_or_sleeping(self):
        self.assertIn("gut",self.dialogue.submit(self.env,"Wie geht es dir?")["text"])
        self.env.bodies[1].thirst=.85
        self.assertIn("großen Durst",self.dialogue.submit(self.env,"Wie geht es dir?")["text"])
        self.env.bodies[1].sleeping=True
        self.assertEqual(self.dialogue.submit(self.env,"Wie geht es dir?")["speaker"],"System")
        self.env.bodies[1].sleeping=False
        self.env.bodies[1].health=0.
        self.assertEqual(self.dialogue.submit(self.env,"Nimm einen Stock")["kind"],"unavailable")
        self.assertIsNone(self.dialogue.active)

    def test_real_pickup_and_drop_via_existing_actions(self):
        e=self.env
        e.ticks=DAY_TICKS//2
        e.lightning_tick=None
        stock=next(o for o in e.objects.values() if o.kind==STICK and o.portable)
        e.bodies[1].position=stock.cell
        e.focus[1]=stock.id
        self.assertEqual(self.dialogue.submit(e,"Nehme Stock")["kind"],"accepted")
        self.assertIsNone(e.held(1))
        self.pair.tick()
        self.assertEqual(self.pair.last_actions[1],TAKE)
        self.assertIs(e.held(1),stock)
        self.assertEqual(self.dialogue.orders[-1].status,"completed")
        self.assertEqual(self.dialogue.history[-1]["text"],"Ich habe einen Stock aufgenommen.")
        self.dialogue.submit(e,"Lege den Stock ab")
        self.pair.tick()
        self.assertEqual(self.pair.last_actions[1],DROP)
        self.assertIsNone(e.held(1))
        self.assertEqual(self.dialogue.orders[-1].status,"completed")

    def test_burning_branch_existing_object(self):
        e=self.env
        e.ticks=DAY_TICKS//2
        e.lightning_tick=None
        oid=min(e.edge_branch_ids)
        e.edge_branch_exposure[oid]=e.edge_branch_thresholds[oid]
        f=e.ignite(e.objects[oid].cell,"forest_edge_spread")
        self.assertIsInstance(f,BurningBranch)
        e.bodies[1].position=f.cell
        e.focus[1]=f.id
        self.dialogue.submit(e,"Nimm den brennenden Ast")
        self.pair.tick()
        self.assertIs(e.held(1),f)
        self.assertEqual(self.dialogue.orders[-1].status,"completed")
        self.assertTrue(e.contact_summary()["night_v35"]["fuel"]["conserved"])

    def test_supported_needs_use_existing_actions(self):
        for phrase,kind,action in (("Trink Wasser","drink",5),("Iss etwas","eat",4),("Ruh dich aus","rest",6)):
            with self.subTest(phrase=phrase):
                p=BenchmarkPair(prophet=True)
                e=p.env
                e.ticks=DAY_TICKS//2
                e.lightning_tick=None
                b=e.bodies[1]
                b.hunger=.6
                b.thirst=.55
                b.fatigue=.6
                b.position=next(iter(e.shore)) if kind=="drink" else next(c for c,n in e.food.items() if n>0) if kind=="eat" else e.beds[1].cell
                p.prophet.submit(e,phrase)
                p.tick()
                self.assertEqual(p.last_actions[1],action)
                self.assertEqual(p.prophet.orders[-1].status,"completed")
                self.assertTrue(e.food_regrowth_stats()["conserved"])
                self.assertEqual(e.water_balance(),e.source_initial_ml)

    def test_word_recognition_does_not_grant_experience(self):
        for phrase,intent in (("Mache Feuer","make_fire"),("Zünde ein Feuer an","make_fire"),
                              ("Erforsche Feuer","research:fire"),("Was weißt du über Feuer?","knowledge:fire"),
                              ("Untersuche einen Stein","research:stone"),("Kennst du den Löwen?","knowledge:lion"),
                              ("Erforsche Wasser","research:water")):
            self.assertEqual(parse_message(phrase),intent)
        self.assertIsNone(parse_message("Erforsche ein Raumschiff"))
        self.assertIsNone(parse_message("Erforsche Feuer und iss Adam"))
        bot=self.pair.subjects[1].bot
        reply=self.dialogue.submit(self.env,"Was weißt du über Feuer?",bot)
        self.assertIn("noch keine gesicherte eigene Erfahrung",reply["text"])
        self.assertFalse(known_work_ignition(self.env,bot))
        self.assertEqual(self.dialogue.submit(self.env,"Erforsche Wasser",bot)["kind"],"unsupported_goal")
        self.assertEqual(self.dialogue.submit(self.env,"Mache Feuer",bot)["kind"],"accepted")
        self.assertIn("weiß aber noch nicht",self.dialogue.history[-1]["text"])
        self.assertFalse(self.env.flames)

    def test_research_fire_requires_actual_inspection(self):
        e=self.env
        e.ticks=DAY_TICKS//2
        e.lightning_tick=None
        e.rain=0.
        oid=min(e.edge_branch_ids)
        e.edge_branch_exposure[oid]=e.edge_branch_thresholds[oid]
        f=e.ignite(e.objects[oid].cell,"forest_edge_spread")
        e.bodies[1].position=f.cell
        e.focus[1]=f.id
        bot=self.pair.subjects[1].bot
        self.dialogue.submit(e,"Erforsche Feuer",bot)
        self.assertNotIn(f.id,e.inspected[1])
        self.pair.tick()
        self.assertEqual(self.pair.last_actions[1],INSPECT)
        self.assertIn(f.id,e.inspected[1])
        self.assertEqual(self.dialogue.orders[-1].status,"completed")
        self.assertTrue(self.dialogue.orders[-1].steps[-1]["investigated"])
        self.assertIn("bereits untersucht",self.dialogue.submit(e,"Was weißt du über Feuer?",bot)["text"])
        self.assertFalse(known_work_ignition(e,bot))

    def test_unknown_make_fire_investigates_without_granting_a_recipe(self):
        e=self.env
        e.ticks=DAY_TICKS//2
        e.lightning_tick=None
        e.rain=0.
        oid=min(e.edge_branch_ids)
        e.edge_branch_exposure[oid]=e.edge_branch_thresholds[oid]
        f=e.ignite(e.objects[oid].cell,"forest_edge_spread")
        e.bodies[1].position=f.cell
        e.focus[1]=f.id
        bot=self.pair.subjects[1].bot
        self.dialogue.submit(e,"Mache Feuer",bot)
        self.pair.tick()
        self.assertEqual(self.pair.last_actions[1],INSPECT)
        self.assertNotEqual(self.dialogue.orders[-1].status,"completed")
        self.assertFalse(known_work_ignition(e,bot))
        self.assertFalse(any(s["action"]=="work_material" for s in self.dialogue.orders[-1].steps))

    def test_known_fire_work_uses_existing_ignition_and_not_background_wildfire(self):
        e=self.env
        e.ticks=DAY_TICKS//2
        e.lightning_tick=None
        e.rain=0.
        e.weather_day=e.ticks//DAY_TICKS
        b=e.bodies[1]
        sticks=[o for o in e.objects.values() if o.kind==STICK and o.portable and o.id not in e.edge_branch_ids]
        held,target,next_target=sticks[:3]
        b.position=held.cell
        e.focus[1]=held.id
        e.apply_object_action(1,TAKE)
        self.assertIs(e.held(1),held)
        target.cell=b.position
        e.focus[1]=target.id
        for _ in range(8):
            e.action_contexts[1]=e.object_context(1)
            e.apply_object_action(1,WORK)
            e.ticks+=1
            if b.position in e.flames:
                break
        self.assertIn(b.position,e.flames)
        bot=self.pair.subjects[1].bot
        self.assertTrue(known_work_ignition(e,bot))
        before=e.fire_counts["ignitions_friction"]
        b.position=next_target.cell
        self.assertNotIn(b.position,e.flames)
        held.cell=b.position
        e.focus[1]=next_target.id
        self.dialogue.submit(e,"Mache Feuer",bot)
        for _ in range(20):
            self.pair.tick()
            if self.dialogue.active is None:
                break
        self.assertEqual(e.fire_counts["ignitions_friction"],before+1)
        self.assertEqual(self.dialogue.orders[-1].status,"completed")
        self.assertTrue(self.dialogue.orders[-1].steps[-1]["ignition"])
        self.assertTrue(e.contact_summary()["night_v35"]["fuel"]["conserved"])

    def test_urgent_needs_preempt_command(self):
        e=self.env
        e.ticks=DAY_TICKS//2
        e.lightning_tick=None
        stock=next(o for o in e.objects.values() if o.kind==STICK and o.portable)
        e.bodies[1].position=stock.cell
        e.focus[1]=stock.id
        e.bodies[1].thirst=.91
        self.dialogue.submit(e,"nimm stock")
        self.pair.tick()
        self.assertEqual(self.dialogue.orders[-1].steps,[])
        self.assertTrue(any("Bedürfnisse" in m["text"] for m in self.dialogue.history))
        self.dialogue.submit(e,"abbrechen")
        self.assertEqual(self.dialogue.orders[-1].status,"cancelled")

    def test_no_intervention_leaves_normal_experiment_identical(self):
        ordinary=BenchmarkPair()
        enabled=self.pair
        enabled.prophet.submit(enabled.env,"Wie geht es dir?")
        enabled.prophet.submit(enabled.env,"Iss den Löwen")
        for _ in range(120):
            self.assertEqual(ordinary.tick(),enabled.tick())
            self.assertEqual(ordinary.last_actions,enabled.last_actions)
        a,b=live_observation(ordinary,"normal"),live_observation(enabled,"prophet")
        self.assertEqual(a["contacts"],b["contacts"])
        self.assertEqual([x.bot.snapshot() for x in ordinary.subjects],
                         [x.bot.snapshot() for x in enabled.subjects])
        self.assertNotIn("prophet",a)
        self.assertEqual(b["prophet"]["recipient"],"Eva")
        self.assertEqual(deepcopy(enabled).prophet.snapshot(),enabled.prophet.snapshot())

    def test_run_metadata_separate(self):
        with TemporaryDirectory() as output:
            a=create_run_directory(output,"3d",LifeSeeds.fixed(),9.81)
            b=create_run_directory(output,"3d",LifeSeeds.fixed(),9.81,prophet=True)
            self.assertNotEqual(a.parent,b.parent)
            data=json.loads((Path(b)/"run.json").read_text())
            self.assertTrue(data["prophet_mode"])
            self.assertEqual(data["simulation_revision"],"37")
            self.assertEqual(data["observer_revision"],"38.1")


if __name__=="__main__":
    unittest.main()
