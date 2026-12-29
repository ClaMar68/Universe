import json
import unittest
from dataclasses import replace
from unittest.mock import patch

from genesis.causal_trial import CausalHabitat
from genesis.experiment import DROP
from genesis.life_benchmark import BenchmarkPair, evaluate_pair, live_observation
from genesis.planning import neighbor
from genesis.rest_trial import REST
from genesis.strategy_trial import StrategyHabitat, StrategyLearner
from genesis.water_trial import DIP, VESSEL


class StrategyTests(unittest.TestCase):
    def setUp(self):
        self.pair = BenchmarkPair(version=29)
        self.env = self.pair.env
        self.bot = self.pair.subjects[0].bot
        self.session = self.bot.session
        self.view = self.env.planning_perception(0,self.env.observe(0))

    def test_initial_room_population_and_resources(self):
        e=self.env
        self.assertIs(type(e),StrategyHabitat)
        self.assertIs(type(self.bot),StrategyLearner)
        self.assertEqual(tuple(b.position for b in e.bodies),e.start_cells)
        self.assertEqual(len(set(e.start_cells)),2)
        furniture={o.cell for o in (*e.beds,*e.chairs,e.table)}
        self.assertTrue(set(e.start_cells)<=e.shelter)
        self.assertFalse(set(e.start_cells)&furniture)
        self.assertFalse({a for a,_ in e.entrances()}&furniture)
        self.assertEqual(e.initial_food,BenchmarkPair(version=28).env.initial_food)
        self.assertEqual(e.water_balance(),8000000)
        self.assertEqual(e.shelter_water(),0)
        self.assertEqual(len(e.beds),2)
        self.assertEqual(len(e.chairs),2)

    def test_two_doors_but_remaining_walls(self):
        e=self.env
        self.assertEqual(e.entrances(),(((3,2),(4,2)),((1,2),(1,1))))
        for a,b in e.entrances():
            self.assertEqual(e.neighbor(a,e.bearing(a,b)),b)
            self.assertEqual(e.neighbor(b,e.bearing(b,a)),a)
            self.assertTrue(e.line_clear(a,b))
            self.assertTrue(e.line_clear(b,a))
            self.assertNotIn(b,e.boulder_cells)
            self.assertNotIn(b,e.pond_cells)
            self.assertNotIn(a,[c for _,c in e.animal_neighbors(e.lion,b)])
            self.assertIn(a,[c for _,c in e.animal_neighbors(e.cat,b)])
        self.assertEqual(e.neighbor((2,2),0),(2,2))
        self.assertFalse(e.line_clear((2,2),(2,1)))
        self.assertFalse(e.line_clear((3,3),(4,3)))
        old=BenchmarkPair(version=28).env
        self.assertEqual(old.entrances(),(((3,2),(4,2)),))
        self.assertFalse(old.line_clear((1,2),(1,1)))
        self.assertNotEqual(old.neighbor((1,2),0),(1,1))

    def test_north_crossings_and_lion_block(self):
        e=self.env
        e.lion.health=e.cat.health=0.
        e.bodies[0].position=(1,2)
        e.bodies[1].position=(3,3)
        e.step((0,REST))
        self.assertEqual(e.bodies[0].position,(1,1))
        e.step((2,REST))
        self.assertEqual(e.bodies[0].position,(1,2))
        self.assertEqual(e.entrance_crossings[0]["north"],2)
        e.lion.health=1.
        for inside,outside in e.entrances():
            e.lion.position=outside
            e.lion_avoid_passage_until=-1
            e.lion_retry_count=0
            before=e.lion.counters["blocked_passage_attempts"]
            CausalHabitat.move_animal(e,e.lion,inside)
            self.assertEqual(e.lion.position,outside)
            self.assertEqual(e.lion.counters["blocked_passage_attempts"],before+1)
        self.assertEqual(live_observation(self.pair,"test")["schema"],"genesis-live-observation-v29")

    def test_entrance_observation_does_not_grant_both(self):
        e=self.env
        self.assertFalse(e.observed_entrances[0])
        e.bodies[0].position=(1,1)
        e.bodies[0].heading=2
        e.observe(0)
        self.assertIn(((1,2),(1,1)),e.observed_entrances[0])
        self.assertNotIn(((1,2),(1,1)),e.observed_entrances[1])

    def test_local_threat_memory_and_alternate_route(self):
        s=self.session
        e=self.env
        cells={(x,y) for x in range(1,5) for y in range(1,5)}
        s.cells=set(cells)
        s.walls={(c,neighbor(c,a)) for c in cells for a in range(4)
                 if neighbor(c,a) in cells and e.neighbor(c,a)==c}
        view=replace(self.view,position=(2,3),tick=30,dangers=(),protection=(),
                     awake=True,noticed_threat=None,sighted_threat=None,elevated=False)
        def route_with_threat(site):
            s.site_encounters.clear()
            s.site_last_seen.clear()
            s.path_cache.clear()
            s.perceive(replace(view,tick=29,noticed_threat=site))
            s.site_encounters[site]=8
            s.site_last_seen[site]=29
            route=s.paths(view)[(3,1)][1]
            pos=view.position
            trace=[pos]
            for a in route:
                pos=neighbor(pos,a)
                trace.append(pos)
            return trace
        self.assertIn((1,1),route_with_threat((4,2)))
        self.assertGreater(s.risk((4,2),30),s.risk((1,1),30))
        self.assertIn((4,2),route_with_threat((1,1)))
        self.assertGreater(s.risk((1,1),180),0.)
        self.assertFalse(self.pair.subjects[1].bot.session.site_encounters)

    def test_strategy_learned_water_trip_and_drop(self):
        b,s=self.bot,self.session
        source,cache=(4,3),(2,3)
        view=replace(self.view,position=source,needs=(.15,.35,.1),energy=.9,
                     tick=100,awake=True,noticed_threat=None,elevated=False,
                     fear=0.,source_reachable=True,source_sites=(source,),
                     held_vessel=123,held_id=123,held_water=0,held_cue="held:10:intact:ground:empty",
                     vessels=(),protection=((cache,.8,.8,0.,.9),),cover_scores=(),dangers=())
        routes={source:{source:(0.,()),cache:(4.,(0,3,3,2))},
                cache:{cache:(0.,()),source:(4.,(0,1,1,2))}}
        b.rate_samples=[10,10,10]
        b.rates=[.001,.0022,.004]
        self.assertIsNone(b.new_water_trip(self.env.observe(0),view,s))
        b.water_relief_samples=4
        b.water_relief_per_ml=.0008
        b.experiences[(DROP,0,0,0,VESSEL,"released")]=1
        with patch.object(b,"knows",return_value=True),patch.object(b,"safe_route",return_value=True),patch.object(s,"paths",side_effect=lambda v:routes[v.position]):
            state=self.env.observe(0)
            target=b.water_target(view,s,cache,120)
            s.peer_visits[cache]=3
            self.assertGreater(b.water_target(view,s,cache,120),target)
            plan=b.new_water_trip(state,view,s)
            self.assertIsNotNone(plan)
            self.assertEqual(plan["cache"],cache)
            self.assertIsNone(b.new_water_trip(state,replace(view,needs=(.1,.95,.1)),s))
            s.trip=plan
            goal,route=b.continue_water_trip(view,s)
            self.assertEqual((goal.action,route),(DIP,()))
            filled=replace(view,held_water=500,tick=101)
            goal,route=b.continue_water_trip(filled,s)
            self.assertEqual(goal.cell,cache)
            self.assertEqual(goal.action,DROP)
            self.assertTrue(route)
            before=replace(filled,position=cache,tick=106,source_reachable=False)
            after=replace(before,tick=107,held_vessel=None,held_water=0,held_id=None,
                          held_cue="",vessels=((123,cache,499,False),))
            s.last_decision_mode="strategic_water"
            s.transition(before,DROP,after)
            self.assertIsNone(s.trip)
            self.assertEqual(s.stats["strategy_water_deposits_ml"],499)

    def test_frozen_evaluation_serialization(self):
        for _ in range(40):
            self.pair.tick()
        bots=[s.bot for s in self.pair.subjects]
        before=[json.dumps(b.snapshot(),sort_keys=True,allow_nan=False) for b in bots]
        result=evaluate_pair(bots,episodes=1)
        self.assertEqual(len(result),2)
        self.assertEqual(before,[json.dumps(b.snapshot(),sort_keys=True,allow_nan=False) for b in bots])


if __name__=="__main__":
    unittest.main()
