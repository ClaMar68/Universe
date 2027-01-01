import unittest
from collections import Counter
from heapq import heappop, heappush
from random import Random
from types import SimpleNamespace
from unittest.mock import Mock, patch

import numpy as np

from genesis.population import CELL, Individual, Population, distance, offset, path_key
from genesis.system_awake import ES_CONTINUOUS, ES_SYSTEM_REQUIRED, SystemAwake
from genesis.wildlife import LocalWildlife, PatchIndex


def reference_path(start,target,known,blocked,avoid):
    if start==target:
        return ()
    if target not in known or target in avoid:
        return None
    heap=[(distance(start,target),0,start)]
    parent={start:None}
    cost={start:0}
    while heap and len(cost)<2000:
        _,g,cell=heappop(heap)
        if g!=cost[cell]:
            continue
        if cell==target:
            result=[]
            while parent[cell] is not None:
                cell,action=parent[cell]
                result.append(action)
            return tuple(result[::-1])
        for action in range(4):
            nxt=offset(cell,action)
            if nxt in avoid or nxt not in known or (cell,nxt) in blocked:
                continue
            new=g+1
            if new<cost.get(nxt,1e9):
                cost[nxt]=new
                parent[nxt]=cell,action
                heappush(heap,(new+distance(nxt,target)/CELL,new,nxt))
    return None


class PathTests(unittest.TestCase):
    def person(self,known,blocked,start):
        return SimpleNamespace(body=SimpleNamespace(position=start),known_cells=known,blocked=blocked,last_visible=known,goal=None,route=(),failed_paths={},disconnected_regions={},path_graph_revision=(),path_graph={})

    def test_exact_reference_on_individual_knowledge(self):
        rng=Random(111)
        sim=SimpleNamespace(performance=Counter(),_occupied_rest_cells=set())
        for _ in range(12):
            known={(x,y) for x in range(-12,13) for y in range(-12,13) if rng.random()>.19}
            cells=sorted(known)
            blocked={(c,offset(c,i)) for c in cells for i in range(4) if rng.random()<.08}
            p=self.person(known,blocked,(0,0))
            sim._occupied_rest_cells=set(rng.sample(cells,3))
            for _ in range(35):
                p.body.position,target=rng.sample(cells,2)
                avoid=sim._occupied_rest_cells-{p.body.position}
                self.assertEqual(Population._path(sim,p,target),reference_path(p.body.position,target,known,blocked,avoid))

    def test_disconnected_cache_and_new_observations(self):
        sim=SimpleNamespace(performance=Counter(),_occupied_rest_cells=set())
        p=self.person({(0,0),(1,0),(3,0),(4,0)},set(),(0,0))
        self.assertIsNone(Population._path(sim,p,(3,0)))
        self.assertIsNone(Population._path(sim,p,(4,0)))
        self.assertEqual(sim.performance['disconnected_path_hits'],1)
        p.known_cells.add((2,0))
        self.assertEqual(Population._path(sim,p,(4,0)),(1,1,1,1))
        p.blocked.add(((2,0),(3,0)))
        self.assertIsNone(Population._path(sim,p,(4,0)))

    def test_incremental_graph_invalidates_affected_neighbours(self):
        sim=SimpleNamespace(performance=Counter(),_occupied_rest_cells=set())
        p=Individual.__new__(Individual)
        p.__dict__.update(self.person({(0,0),(1,0),(3,0)},set(),(0,0)).__dict__)
        self.assertIsNone(Population._path(sim,p,(3,0)))
        self.assertIn(path_key((0,0)),p.path_graph)
        self.assertIn(path_key((1,0)),p.path_graph)
        p.remember_cell((2,0))
        self.assertIn(path_key((0,0)),p.path_graph)
        self.assertNotIn(path_key((1,0)),p.path_graph)
        self.assertEqual(Population._path(sim,p,(3,0)),(1,1,1))
        p.remember_barrier(((1,0),(2,0)))
        self.assertNotIn(path_key((1,0)),p.path_graph)
        self.assertNotIn(path_key((2,0)),p.path_graph)
        self.assertIsNone(Population._path(sim,p,(3,0)))

    def test_search_limit_and_route_order(self):
        sim=SimpleNamespace(performance=Counter(),_occupied_rest_cells=set())
        known={(x,y) for x in range(75) for y in range(75)} | {(100,100)}
        p=self.person(known,set(),(0,0))
        self.assertIsNone(Population._path(sim,p,(100,100)))
        self.assertFalse(p.disconnected_regions)
        self.assertEqual(Population._path(sim,p,(2,2)),reference_path((0,0),(2,2),known,set(),set()))


class WildlifeTests(unittest.TestCase):
    def test_spatial_index_exact_distances_ties_and_availability(self):
        rng=np.random.default_rng(42)
        points=np.concatenate((rng.uniform(-100,100,(800,2)),np.array([[0,1],[0,-1],[0,1],[2,0]])))
        index=PatchIndex(points)
        for i in range(150):
            pos=np.zeros(2) if i<10 else rng.uniform(-100,100,2)
            radius=2. if i<10 else rng.uniform(.1,40)
            available=rng.random(len(points))>.3
            distances=np.linalg.norm(points-pos,axis=1)
            valid=available & (distances<radius)
            expected=int(np.argmin(np.where(valid,distances,np.inf))) if valid.any() else -1
            self.assertEqual(index.nearest(pos,radius,available),expected)
        self.assertEqual(PatchIndex(np.empty((0,2))).nearest(np.zeros(2),10,np.empty(0,bool)),-1)

    def test_candidate_fast_path_matches_all_terrain_checks(self):
        rng=np.random.default_rng(111)
        model=LocalWildlife.__new__(LocalWildlife)
        model.radius=100.
        model.resolution=2.
        model.axis=np.arange(-100,102,2)
        model.land=rng.random((101,101))>.04
        model.water=~model.land
        for _ in range(20):
            p=rng.uniform(-105,105,(54,2))
            candidates=p[:,None]+rng.uniform(-20,20,(54,21,2))
            candidates[:,-1]=p
            goals=p+rng.uniform(-20,20,p.shape)
            aquatic=rng.random(len(p))<.2
            fractions=np.linspace(0,1,29)
            paths=p[:,None,None]+(candidates-p[:,None])[:,:,None]*fractions[None,None,:,None]
            valid=model._valid(paths,aquatic)
            scores=np.linalg.norm(candidates-goals[:,None],axis=2)+np.where(valid,0.,1e8)
            expected=candidates[np.arange(len(p)),np.argmin(scores,axis=1)]
            np.testing.assert_array_equal(model._choose_end(p,candidates,goals,aquatic),expected)


class PowerTests(unittest.TestCase):
    def test_system_only_on_while_running(self):
        api=Mock(return_value=ES_CONTINUOUS)
        guard=SystemAwake(api)
        guard.set_active(False)
        guard.set_active(True)
        guard.set_active(True)
        guard.set_active(False)
        guard.set_active(True)
        guard.close()
        self.assertEqual([x.args[0] for x in api.call_args_list],[ES_CONTINUOUS|ES_SYSTEM_REQUIRED,ES_CONTINUOUS,ES_CONTINUOUS|ES_SYSTEM_REQUIRED,ES_CONTINUOUS])

    def test_exception_releases_request(self):
        api=Mock(return_value=ES_CONTINUOUS)
        with self.assertRaises(RuntimeError):
            with SystemAwake(api) as guard:
                guard.set_active(True)
                raise RuntimeError()
        self.assertEqual(api.call_args.args,(ES_CONTINUOUS,))

    def test_unavailable_platform_is_noop(self):
        with patch('genesis.system_awake.windows_execution_state',return_value=None):
            with SystemAwake() as guard:
                guard.set_active(True)
                self.assertFalse(guard.active)


if __name__=='__main__':
    unittest.main()
