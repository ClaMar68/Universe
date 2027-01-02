import unittest
from unittest.mock import patch

from genesis.ecosystem import Ecosystem
from genesis.local_weather import SUMMER_START
from genesis.population import Population, STEP, TASTE_MATERIAL, WRAP_MATERIAL, STRIKE_MATERIAL, WATCH
from genesis.foresight import Foresight
from genesis.materials import CODE
from test_habitat import fixture


class Population115Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.world=fixture()

    def create(self):
        pop=Population(Ecosystem(self.world,20334247,calendar_offset_days=SUMMER_START))
        a=pop.people[0]
        a.body.hunger=.3
        a.body.thirst=.1
        a.body.fatigue=.1
        return pop,a

    def hand(self,pop,a,kind,mass,**kw):
        item=pop.materials._add(kind,mass,a.body.position,**kw)
        pop.materials._remove_from_ground(item)
        item.owner=a.name
        a.hands.append(item.identity)
        return item

    def step(self,pop,a,action,repeat=None):
        state=pop._sense(a,45.,())
        a.practical_choice=repeat
        a.last_material_result=""
        a.last_material_signature=()
        a.last_ignition_id=None
        pop.plan=((action,0,a.body.position,a.body.position,state,False),pop.plan[1])
        pop.end=pop.time+STEP
        pop._complete()

    def test_food_damage_fatal_even_with_recovery(self):
        pop,a=self.create()
        self.hand(pop,a,"meat",.3,age=2.,temperature_c=20.)
        a.body.health=.00001
        self.step(pop,a,TASTE_MATERIAL)
        self.assertFalse(a.body.alive)
        self.assertEqual(a.death,"food_contamination")
        self.assertTrue(a.death_factors["action_fatal"])
        self.assertGreater(a.death_factors["last_action_damage"]["food_contamination"],0.)
        self.assertGreater(a.death_factors["last_step_damage"]["food_contamination"],0.)

    def test_hot_food_death_report(self):
        pop,a=self.create()
        self.hand(pop,a,"fruit",.3,temperature_c=100.)
        a.body.health=.00001
        self.step(pop,a,TASTE_MATERIAL)
        self.assertEqual(a.death,"food_heat")
        self.assertFalse(a.body.alive)

    def test_causal_warmth_and_actual_practical_reproduction(self):
        pop,a=self.create()
        self.hand(pop,a,"hide",.5,area=.8,wet=.05)
        self.step(pop,a,WRAP_MATERIAL)
        self.assertGreater(a.insulation,.5)
        key=next(k for k in a.foresight.practices if k[0]==WRAP_MATERIAL)
        self.assertEqual(a.foresight.practice(key).materials,("hide",))
        self.assertGreater(a.foresight.practice(key).heat_gain,5.)
        pop.materials.interact(a,"unwrap_material")
        a.foresight.attempt(key,"repeat",pop.ticks)
        self.step(pop,a,WRAP_MATERIAL,(key,"repeat"))
        self.assertEqual(a.foresight.stats["practical_reproductions"],1)
        self.assertEqual(a.foresight.stats["useful_reproductions"],1)
        self.assertEqual(a.foresight.repeat_results[WRAP_MATERIAL,"wrapped","wrapped",True],1)
        self.assertGreater(pop.progress()["warmth"]["clothing"]["worn_person_hours"],0.)
        self.assertEqual(pop.research_report()["planned_repetition_results"][0]["count"],1)

    def test_spark_without_fuel_is_not_fire_and_fuel_is_reported(self):
        pop,a=self.create()
        self.hand(pop,a,"flint",.3)
        self.hand(pop,a,"pyrite",.3)
        for v in pop.materials.ground_items(a.body.position):
            pop.materials._remove(v)
        with patch.object(pop.materials.rng,"random",return_value=0.):
            self.step(pop,a,STRIKE_MATERIAL)
            self.assertEqual(a.last_material_result,"spark")
            self.assertEqual(pop.materials.stats["human_ignitions"],0)
            fuel=pop.materials._add("grass",.20,a.body.position,wet=.05)
            self.step(pop,a,STRIKE_MATERIAL)
            self.assertEqual(a.last_material_result,"ignited_by_spark")
            self.assertTrue(fuel.burning)
            self.assertEqual(a.last_material_signature,("flint","grass","pyrite"))
            self.assertEqual(pop.materials.stats["spark_with_suitable_fuel"],1)
            key=next(k for k in a.foresight.practices if k[2]=="ignited_by_spark")
            self.assertEqual(a.foresight.practice(key).heat_gain,0.)
            self.step(pop,a,WATCH)
            self.assertGreater(a.foresight.practice(key).heat_gain,.5)
            self.assertEqual(a.foresight.stats["delayed_warmth_associations"],1)
            self.assertGreater(pop.materials.stats["human_ground_fire_seconds"],0.)

    def test_unrelated_heat_does_not_confirm_ignition(self):
        f=Foresight()
        context=(0,)*29
        key=f.remember(STRIKE_MATERIAL,context,"ignited_by_spark",(0,0),1)
        f.watch_effect(key,(0,0),0.,1,source=99)
        f.observe_delayed((0,0),10.,2,source_heat=0.)
        self.assertEqual(f.practice(key).heat_gain,0.)
        f.observe_delayed((0,0),10.,3,source_heat=4.)
        self.assertEqual(f.practice(key).heat_gain,4.)

    def test_successful_ignition_requires_observed_extra_material_for_direct_repeat(self):
        f=Foresight()
        c=[0]*29
        c[7]=CODE["flint"]*3
        c[8]=CODE["pyrite"]*3
        original=tuple(c)+(((CODE["grass"],1),),)
        missing=tuple(c)+((),)
        key=f.remember(STRIKE_MATERIAL,original,"ignited_by_spark",(2,2),1,heat_gain=3.,materials=("flint","grass","pyrite"))
        allowed=[True]*32
        self.assertEqual(f.useful_practice(original,allowed,2)[1],"repeat")
        self.assertEqual(f.useful_practice(missing,allowed,3)[1],"seek")
        self.assertEqual(f.practice(key).materials,("flint","grass","pyrite"))


if __name__=="__main__":
    unittest.main()
